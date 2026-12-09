from django.db.models import Count
from django.utils import timezone
from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response

from accounts.permissions import IsAdminRole, IsFormateurOrAdmin
from audit.services import log_action

from .models import (
    Category,
    Chapter,
    Course,
    CourseAccessGrant,
    CourseStatus,
    Enrollment,
    Lesson,
    LessonResource,
    Module,
    School,
)
from .serializers import (
    AccessGrantSerializer,
    AdminCategorySerializer,
    AdminSchoolSerializer,
    StudioChapterSerializer,
    StudioCourseDetailSerializer,
    StudioCourseSerializer,
    StudioLessonSerializer,
    StudioModuleSerializer,
    StudioResourceSerializer,
)
from .services import assert_course_editable, course_has_content, is_admin

PARSERS = [JSONParser, MultiPartParser, FormParser]
METHODS = ["get", "post", "patch", "delete", "head", "options"]


def require_confirm(request):
    if request.query_params.get("confirm") != "true":
        raise ValidationError({"detail": "Confirmation requise : ajoutez ?confirm=true à la requête."})


# ============================================================ Studio : formations
class StudioCourseViewSet(viewsets.ModelViewSet):
    permission_classes = [IsFormateurOrAdmin]
    parser_classes = PARSERS
    http_method_names = METHODS

    def get_serializer_class(self):
        return StudioCourseDetailSerializer if self.action == "retrieve" else StudioCourseSerializer

    def get_queryset(self):
        qs = Course.objects.annotate(
            lessons_count=Count("modules__chapters__lessons", distinct=True),
            enrollments_count=Count("enrollments", distinct=True),
        )
        if self.action == "retrieve":
            qs = qs.prefetch_related("modules__chapters__lessons")
        if not is_admin(self.request.user):
            qs = qs.filter(instructor=self.request.user)
        status = self.request.query_params.get("status")
        if status in CourseStatus.values:
            qs = qs.filter(status=status)
        q = self.request.query_params.get("q", "").strip()
        if q:
            qs = qs.filter(title__icontains=q)
        return qs.order_by("-created_at", "-id")

    def get_serializer_context(self):
        ctx = super().get_serializer_context()
        ctx["full_access"] = True
        return ctx

    def perform_create(self, serializer):
        actor = self.request.user
        course = serializer.save(**({} if is_admin(actor) else {"instructor": actor}))
        log_action("course.created", self.request, target=course)

    def destroy(self, request, *args, **kwargs):
        course = self.get_object()
        require_confirm(request)
        if not is_admin(request.user) and course.status not in (CourseStatus.DRAFT, CourseStatus.REJECTED):
            raise ValidationError({"detail": "Seule une formation en brouillon ou refusée peut être supprimée."})
        if course.enrollments.exists():
            raise ValidationError(
                {"detail": "Des étudiants sont inscrits : dépubliez la formation au lieu de la supprimer."}
            )
        log_action("course.deleted", request, target=course)
        course.delete()
        return Response(status=204)

    def _transition(self, request, course, new_status, action_name, allowed_from=None, **extra):
        if allowed_from is not None and course.status not in allowed_from:
            raise ValidationError({"detail": f"Action impossible depuis l'état « {course.get_status_display()} »."})
        course.status = new_status
        for key, value in extra.items():
            setattr(course, key, value)
        course.save(update_fields=["status", *extra.keys(), "updated_at"])
        log_action(action_name, request, target=course, metadata={"status": new_status})
        from learning.services import notify_course_event

        notify_course_event(course, action_name.split(".")[1], request.user)
        return Response(StudioCourseSerializer(course, context=self.get_serializer_context()).data)

    @action(detail=True, methods=["post"])
    def submit(self, request, pk=None):
        course = self.get_object()
        if not course_has_content(course):
            raise ValidationError({"detail": "Ajoutez au moins une leçon avant de soumettre la formation."})
        return self._transition(
            request, course, CourseStatus.PENDING_REVIEW, "course.submitted",
            allowed_from=(CourseStatus.DRAFT, CourseStatus.REJECTED, CourseStatus.UNPUBLISHED),
            review_note="",
        )

    @action(detail=True, methods=["post"], permission_classes=[IsAdminRole])
    def publish(self, request, pk=None):
        course = self.get_object()
        if not course_has_content(course):
            raise ValidationError({"detail": "Impossible de publier une formation sans leçon."})
        return self._transition(
            request, course, CourseStatus.PUBLISHED, "course.published",
            allowed_from=(CourseStatus.DRAFT, CourseStatus.PENDING_REVIEW, CourseStatus.REJECTED, CourseStatus.UNPUBLISHED),
            published_at=timezone.now(), review_note="",
        )

    @action(detail=True, methods=["post"], permission_classes=[IsAdminRole])
    def reject(self, request, pk=None):
        course = self.get_object()
        note = str(request.data.get("note", "")).strip()
        if not note:
            raise ValidationError({"note": "Indiquez le motif du refus."})
        return self._transition(
            request, course, CourseStatus.REJECTED, "course.rejected",
            allowed_from=(CourseStatus.PENDING_REVIEW,), review_note=note,
        )

    @action(detail=True, methods=["post"], permission_classes=[IsAdminRole])
    def unpublish(self, request, pk=None):
        course = self.get_object()
        return self._transition(
            request, course, CourseStatus.UNPUBLISHED, "course.unpublished",
            allowed_from=(CourseStatus.PUBLISHED,),
        )


# ============================================================ Studio : contenu (modules, chapitres, leçons, ressources)
class ChildViewSet(viewsets.ModelViewSet):
    permission_classes = [IsFormateurOrAdmin]
    parser_classes = PARSERS
    http_method_names = METHODS
    model = None
    owner_path = ""
    filter_param = ""
    filter_field = ""

    def get_queryset(self):
        qs = self.model.objects.all()
        if not is_admin(self.request.user):
            qs = qs.filter(**{self.owner_path: self.request.user})
        value = self.request.query_params.get(self.filter_param)
        if value and value.isdigit():
            qs = qs.filter(**{self.filter_field: int(value)})
        return qs

    def course_of(self, obj):
        raise NotImplementedError

    def perform_destroy(self, instance):
        assert_course_editable(self.request.user, self.course_of(instance))
        instance.delete()


class StudioModuleViewSet(ChildViewSet):
    serializer_class = StudioModuleSerializer
    model = Module
    owner_path = "course__instructor"
    filter_param, filter_field = "course", "course_id"

    def course_of(self, obj):
        return obj.course


class StudioChapterViewSet(ChildViewSet):
    serializer_class = StudioChapterSerializer
    model = Chapter
    owner_path = "module__course__instructor"
    filter_param, filter_field = "module", "module_id"

    def course_of(self, obj):
        return obj.module.course


class StudioLessonViewSet(ChildViewSet):
    serializer_class = StudioLessonSerializer
    model = Lesson
    owner_path = "chapter__module__course__instructor"
    filter_param, filter_field = "chapter", "chapter_id"

    def course_of(self, obj):
        return obj.chapter.module.course


class StudioResourceViewSet(ChildViewSet):
    serializer_class = StudioResourceSerializer
    model = LessonResource
    owner_path = "lesson__chapter__module__course__instructor"
    filter_param, filter_field = "lesson", "lesson_id"

    def course_of(self, obj):
        return obj.lesson.chapter.module.course


# ============================================================ Administration : écoles, catégories, accès
class AdminSchoolViewSet(viewsets.ModelViewSet):
    serializer_class = AdminSchoolSerializer
    permission_classes = [IsAdminRole]
    http_method_names = METHODS
    queryset = School.objects.all()

    def perform_create(self, serializer):
        log_action("school.created", self.request, target=serializer.save())

    def perform_update(self, serializer):
        log_action("school.updated", self.request, target=serializer.save())

    def destroy(self, request, *args, **kwargs):
        school = self.get_object()
        require_confirm(request)
        if Course.objects.filter(category__school=school).exists():
            raise ValidationError({"detail": "Cette école contient des formations : déplacez-les ou supprimez-les d'abord."})
        log_action("school.deleted", request, target=school)
        school.delete()
        return Response(status=204)


class AdminCategoryViewSet(viewsets.ModelViewSet):
    serializer_class = AdminCategorySerializer
    permission_classes = [IsAdminRole]
    http_method_names = METHODS

    def get_queryset(self):
        qs = Category.objects.select_related("school")
        school = self.request.query_params.get("school")
        if school and school.isdigit():
            qs = qs.filter(school_id=int(school))
        return qs

    def perform_create(self, serializer):
        log_action("category.created", self.request, target=serializer.save())

    def perform_update(self, serializer):
        log_action("category.updated", self.request, target=serializer.save())

    def destroy(self, request, *args, **kwargs):
        category = self.get_object()
        require_confirm(request)
        if category.courses.exists():
            raise ValidationError({"detail": "Cette catégorie contient des formations."})
        log_action("category.deleted", request, target=category)
        category.delete()
        return Response(status=204)


class AdminAccessGrantViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    viewsets.GenericViewSet,
):
    """Accès exceptionnels / Premium accordés manuellement (créent aussi l'inscription)."""

    serializer_class = AccessGrantSerializer
    permission_classes = [IsAdminRole]

    def get_queryset(self):
        qs = CourseAccessGrant.objects.select_related("user", "course").order_by("-created_at", "-id")
        p = self.request.query_params
        for key in ("course", "user"):
            if p.get(key, "").isdigit():
                qs = qs.filter(**{f"{key}_id": int(p[key])})
        return qs

    def perform_create(self, serializer):
        grant = serializer.save(granted_by=self.request.user)
        Enrollment.objects.get_or_create(user=grant.user, course=grant.course)
        log_action(
            "access.granted", self.request, target=grant.course,
            metadata={"user_id": grant.user_id, "reason": grant.reason},
        )

    @action(detail=True, methods=["post"])
    def revoke(self, request, pk=None):
        grant = self.get_object()
        if grant.revoked_at is None:
            grant.revoked_at = timezone.now()
            grant.save(update_fields=["revoked_at"])
            log_action("access.revoked", request, target=grant.course, metadata={"user_id": grant.user_id})
        return Response(AccessGrantSerializer(grant, context=self.get_serializer_context()).data)
