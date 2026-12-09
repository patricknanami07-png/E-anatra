import mimetypes
import os
from urllib.parse import quote

from django.conf import settings
from django.core import signing
from django.db.models import Case, Count, IntegerField, Prefetch, Q, When
from django.http import FileResponse, HttpResponse, HttpResponseForbidden
from django.shortcuts import get_object_or_404
from django.views.decorators.http import require_http_methods
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.generics import ListAPIView
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import Role, User

from .models import (
    Category,
    Course,
    CourseStatus,
    Enrollment,
    Favorite,
    Lesson,
    LessonResource,
    School,
)
from .serializers import (
    CatalogCourseDetailSerializer,
    CatalogCourseListSerializer,
    LessonDetailSerializer,
    PublicCategorySerializer,
    PublicInstructorSerializer,
    PublicSchoolSerializer,
)
from .services import (
    access_denied_payload,
    can_access_lesson,
    has_full_access,
)

FILE_SALT = "course-resource-file"


def published_with_counts():
    return Course.objects.filter(status=CourseStatus.PUBLISHED).annotate(
        lessons_count=Count("modules__chapters__lessons", distinct=True),
        enrollments_count=Count("enrollments", distinct=True),
    )


def user_context(request):
    ctx = {"request": request, "enrolled_ids": set(), "favorite_ids": set()}
    user = request.user
    if user.is_authenticated:
        ctx["enrolled_ids"] = set(Enrollment.objects.filter(user=user).values_list("course_id", flat=True))
        ctx["favorite_ids"] = set(Favorite.objects.filter(user=user).values_list("course_id", flat=True))
    return ctx


def ordered_by_ids(queryset, ids):
    """Restitue les formations dans l'ordre de `ids` sans jointure multivaluée (pas de doublons)."""
    if not ids:
        return queryset.none()
    position = Case(*[When(pk=pk, then=pos) for pos, pk in enumerate(ids)], output_field=IntegerField())
    return queryset.filter(pk__in=ids).annotate(list_position=position).order_by("list_position")


# ------------------------------------------------------------------ Catalogue public
class SchoolViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = PublicSchoolSerializer
    permission_classes = [AllowAny]
    pagination_class = None
    lookup_field = "slug"

    def get_queryset(self):
        categories = Category.objects.annotate(
            published_count=Count("courses", filter=Q(courses__status=CourseStatus.PUBLISHED))
        )
        return School.objects.filter(is_active=True).prefetch_related(Prefetch("categories", queryset=categories))


class CategoryViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = PublicCategorySerializer
    permission_classes = [AllowAny]
    pagination_class = None
    lookup_field = "slug"

    def get_queryset(self):
        qs = Category.objects.filter(school__is_active=True).annotate(
            published_count=Count("courses", filter=Q(courses__status=CourseStatus.PUBLISHED))
        )
        school = self.request.query_params.get("school")
        if school:
            qs = qs.filter(school__slug=school)
        return qs


class InstructorListView(ListAPIView):
    serializer_class = PublicInstructorSerializer
    permission_classes = [AllowAny]
    pagination_class = None

    def get_queryset(self):
        return (
            User.objects.filter(role=Role.FORMATEUR, is_active=True)
            .annotate(courses_count=Count("courses_taught", filter=Q(courses_taught__status=CourseStatus.PUBLISHED)))
            .filter(courses_count__gt=0)
            .order_by("first_name", "id")
        )


ORDERINGS = {
    "recent": ("-published_at", "-id"),
    "title": ("title", "id"),
    "price": ("price", "id"),
    "-price": ("-price", "id"),
    "popular": ("-enrollments_count", "-id"),
}


class CatalogCourseViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [AllowAny]
    lookup_field = "slug"

    def get_serializer_class(self):
        return CatalogCourseDetailSerializer if self.action == "retrieve" else CatalogCourseListSerializer

    def get_serializer_context(self):
        return user_context(self.request)

    def get_queryset(self):
        qs = published_with_counts().select_related("category__school", "instructor")
        if self.action == "retrieve":
            lessons = Lesson.objects.select_related("chapter__module")
            qs = qs.prefetch_related("modules__chapters", Prefetch("modules__chapters__lessons", queryset=lessons))
        p = self.request.query_params
        if p.get("school"):
            qs = qs.filter(category__school__slug=p["school"])
        if p.get("category"):
            qs = qs.filter(category__slug=p["category"])
        if p.get("level"):
            qs = qs.filter(level=p["level"])
        if p.get("access") == "free":
            qs = qs.filter(is_premium=False)
        elif p.get("access") == "premium":
            qs = qs.filter(is_premium=True)
        for key, lookup in (("price_min", "price__gte"), ("price_max", "price__lte")):
            try:
                if p.get(key):
                    qs = qs.filter(**{lookup: float(p[key])})
            except ValueError:
                pass
        q = p.get("q", "").strip()
        if q:
            qs = qs.filter(Q(title__icontains=q) | Q(summary__icontains=q) | Q(skills__icontains=q))
        return qs.order_by(*ORDERINGS.get(p.get("ordering"), ORDERINGS["recent"]))

    def retrieve(self, request, *args, **kwargs):
        course = self.get_object()
        ctx = self.get_serializer_context()
        ctx["full_access"] = has_full_access(request.user, course)
        return Response(CatalogCourseDetailSerializer(course, context=ctx).data)

    @action(detail=True, methods=["post"], permission_classes=[IsAuthenticated])
    def enroll(self, request, slug=None):
        course = self.get_object()
        from moderation.services import active_restriction, restriction_payload

        sanction = active_restriction(request.user, "COURSES")
        if sanction is not None:
            return Response(restriction_payload(sanction), status=403)
        if course.is_premium and not has_full_access(request.user, course):
            return Response(
                {"detail": "Formation Premium : un accès actif est nécessaire.", "code": "premium_required"},
                status=403,
            )
        _, created = Enrollment.objects.get_or_create(user=request.user, course=course)
        return Response({"enrolled": True}, status=201 if created else 200)

    @action(detail=True, methods=["post", "delete"], permission_classes=[IsAuthenticated])
    def favorite(self, request, slug=None):
        course = self.get_object()
        if request.method == "POST":
            Favorite.objects.get_or_create(user=request.user, course=course)
            return Response({"favorite": True}, status=201)
        Favorite.objects.filter(user=request.user, course=course).delete()
        return Response(status=204)


# ------------------------------------------------------------------ Espace étudiant
class MyEnrollmentsView(ListAPIView):
    serializer_class = CatalogCourseListSerializer

    def get_serializer_context(self):
        return user_context(self.request)

    def get_queryset(self):
        ids = list(
            Enrollment.objects.filter(user=self.request.user).order_by("-enrolled_at", "-id").values_list("course_id", flat=True)
        )
        return ordered_by_ids(published_with_counts().select_related("category__school", "instructor"), ids)


class MyFavoritesView(ListAPIView):
    serializer_class = CatalogCourseListSerializer

    def get_serializer_context(self):
        return user_context(self.request)

    def get_queryset(self):
        ids = list(
            Favorite.objects.filter(user=self.request.user).order_by("-created_at", "-id").values_list("course_id", flat=True)
        )
        return ordered_by_ids(published_with_counts().select_related("category__school", "instructor"), ids)


class LessonDetailView(APIView):
    def get(self, request, pk):
        lesson = get_object_or_404(
            Lesson.objects.select_related("chapter__module__course").prefetch_related("resources"), pk=pk
        )
        if not can_access_lesson(request.user, lesson):
            return Response(access_denied_payload(request.user, lesson), status=403)
        from learning.services import touch_lesson

        touch_lesson(request.user, lesson)
        return Response(LessonDetailSerializer(lesson, context={"request": request}).data)


class ResourceLinkView(APIView):
    """Délivre un lien signé et temporaire (les balises <video>/<iframe> ne peuvent pas envoyer de jeton)."""

    def get(self, request, pk):
        resource = get_object_or_404(LessonResource.objects.select_related("lesson__chapter__module__course"), pk=pk)
        if not can_access_lesson(request.user, resource.lesson):
            return Response(access_denied_payload(request.user, resource.lesson), status=403)
        token = signing.dumps({"r": resource.pk, "u": request.user.pk}, salt=FILE_SALT)
        return Response({"url": f"/api/files/{token}/", "expires_in": settings.FILE_LINK_MAX_AGE})


def ranged_file_response(request, handle, size, content_type):
    """Réponse de fichier avec prise en charge de l'en-tête Range (lecture partielle des vidéos)."""
    import re as _re

    from django.http import StreamingHttpResponse

    match = _re.match(r"^bytes=(\d*)-(\d*)$", request.headers.get("Range", "").strip())
    if not match or not (match.group(1) or match.group(2)):
        response = FileResponse(handle, content_type=content_type)
        response["Accept-Ranges"] = "bytes"
        return response
    first, last = match.groups()
    if first == "":
        start, end = max(size - int(last), 0), size - 1
    else:
        start, end = int(first), min(int(last) if last else size - 1, size - 1)
    if start > end or start >= size:
        handle.close()
        response = HttpResponse(status=416)
        response["Content-Range"] = f"bytes */{size}"
        return response
    handle.seek(start)
    remaining = end - start + 1

    def chunks():
        left = remaining
        try:
            while left > 0:
                data = handle.read(min(65536, left))
                if not data:
                    break
                left -= len(data)
                yield data
        finally:
            handle.close()

    response = StreamingHttpResponse(chunks(), status=206, content_type=content_type)
    response["Content-Range"] = f"bytes {start}-{end}/{size}"
    response["Content-Length"] = str(remaining)
    response["Accept-Ranges"] = "bytes"
    return response


@require_http_methods(["GET", "HEAD"])
def resource_file(request, token):
    """Sert un fichier privé après contrôle de la signature ET des droits au moment de la lecture."""
    try:
        data = signing.loads(token, salt=FILE_SALT, max_age=settings.FILE_LINK_MAX_AGE)
    except signing.BadSignature:
        return HttpResponseForbidden("Lien invalide ou expiré.")
    resource = (
        LessonResource.objects.select_related("lesson__chapter__module__course").filter(pk=data.get("r")).first()
    )
    user = User.objects.filter(pk=data.get("u"), is_active=True).first()
    if resource is None or user is None or not can_access_lesson(user, resource.lesson):
        return HttpResponseForbidden("Accès refusé.")

    name = resource.file.name
    content_type = mimetypes.guess_type(resource.original_name or name)[0] or "application/octet-stream"
    disposition = "inline" if resource.kind in ("VIDEO", "PDF", "IMAGE") else "attachment"
    filename = resource.original_name or os.path.basename(name)
    if settings.USE_X_ACCEL:
        response = HttpResponse(content_type=content_type)
        response["X-Accel-Redirect"] = "/protected/" + quote(name)
    else:
        response = ranged_file_response(request, resource.file.open("rb"), resource.file.size, content_type)
    response["Content-Disposition"] = f"{disposition}; filename*=UTF-8''{quote(filename)}"
    response["Cache-Control"] = "private, max-age=3600"
    return response

