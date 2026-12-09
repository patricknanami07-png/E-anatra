import os
from datetime import timedelta

from django.db import transaction
from django.http import Http404
from django.db.models import F, Q, Sum
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import ValidationError
from rest_framework.generics import ListAPIView
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import Role, User
from courses.models import Course, CourseStatus, Enrollment, Lesson
from courses.serializers import CatalogCourseListSerializer
from courses.services import can_access_lesson, access_denied_payload, is_course_staff
from courses.views import published_with_counts, user_context

from . import services
from .files import check_student_upload, can_read_answer_file, make_answer_token
from .models import (
    Answer, Assessment, Attempt, AttemptStatus, Badge, Challenge, CourseCompletion, LessonProgress,
    Notification, NotificationSettings, QuestionKind, UserBadge, UserStats, XPEvent,
)
from .payloads import assessment_info, attempt_payload
from .serializers import (
    AnswersInputSerializer, NotificationSerializer, NotificationSettingsSerializer,
)


def deny(error, http_status=403):
    return Response(error, status=http_status)


def visible_course(user, slug):
    course = get_object_or_404(Course.objects.select_related("category__school", "instructor"), slug=slug)
    if course.status != CourseStatus.PUBLISHED and not is_course_staff(user, course):
        raise Http404
    return course


# ============================================================ Progression
class LessonCompleteView(APIView):
    def _lesson(self, request, pk):
        lesson = get_object_or_404(Lesson.objects.select_related("chapter__module__course"), pk=pk)
        if not can_access_lesson(request.user, lesson):
            return lesson, Response(access_denied_payload(request.user, lesson), status=403)
        return lesson, None

    def _summary(self, request, lesson):
        course = lesson.chapter.module.course
        progress = services.course_progress(request.user, course)
        stats = services.stats_for(request.user)
        return {
            "completed": LessonProgress.objects.filter(user=request.user, lesson=lesson, completed_at__isnull=False).exists(),
            "course_percent": progress["percent"], "course_completed": progress["completed"],
            "next_lesson_id": progress["next_lesson_id"], "xp": stats.total_xp, "level": stats.level,
        }

    def post(self, request, pk):
        lesson, denied = self._lesson(request, pk)
        if denied:
            return denied
        services.complete_lesson(request.user, lesson)
        return Response(self._summary(request, lesson))

    def delete(self, request, pk):
        lesson, denied = self._lesson(request, pk)
        if denied:
            return denied
        services.uncomplete_lesson(request.user, lesson)
        return Response(self._summary(request, lesson))


class CourseProgressView(APIView):
    def get(self, request, slug):
        course = visible_course(request.user, slug)
        return Response({"course": {"id": course.pk, "slug": course.slug, "title": course.title},
                         **services.course_progress(request.user, course)})


class CourseAssessmentsView(APIView):
    def get(self, request, slug):
        course = visible_course(request.user, slug)
        staff = is_course_staff(request.user, course)
        items = []
        for assessment in course.assessments.all():
            if not assessment.is_published and not staff:
                continue
            info = assessment_info(request.user, assessment)
            info["locked"] = services.assessment_access_error(request.user, assessment) is not None
            items.append(info)
        return Response(items)


# ============================================================ Évaluations
def get_assessment(user, pk):
    assessment = get_object_or_404(Assessment.objects.select_related("course"), pk=pk)
    error = services.assessment_access_error(user, assessment)
    return assessment, error


class AssessmentInfoView(APIView):
    def get(self, request, pk):
        assessment, error = get_assessment(request.user, pk)
        if error:
            return deny(error, 404 if error["code"] == "unavailable" else 403)
        return Response(assessment_info(request.user, assessment))


class StartAttemptView(APIView):
    def post(self, request, pk):
        assessment, error = get_assessment(request.user, pk)
        if error:
            return deny(error, 404 if error["code"] == "unavailable" else 403)
        services.close_expired(request.user)
        current = Attempt.objects.filter(user=request.user, assessment=assessment, status=AttemptStatus.IN_PROGRESS).first()
        if current is None:
            blocker = services.start_blocker(request.user, assessment)
            if blocker:
                return deny(blocker, 409)
        attempt, created = services.start_attempt(request.user, assessment)
        return Response(attempt_payload(attempt), status=201 if created else 200)


def own_attempt(request, pk):
    attempt = get_object_or_404(
        Attempt.objects.select_related("assessment__course", "user"), pk=pk, user=request.user
    )
    return services.finalize_if_expired(attempt)


class AttemptDetailView(APIView):
    def get(self, request, pk):
        return Response(attempt_payload(own_attempt(request, pk)))


class SaveAnswersView(APIView):
    def put(self, request, pk):
        attempt = own_attempt(request, pk)
        if not services.can_edit_answers(attempt):
            return deny({"code": "attempt_closed", "detail": "Cette tentative est terminée."}, 409)
        serializer = AnswersInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        questions = {q.pk: q for q in attempt.assessment.questions.prefetch_related("choices")}
        with transaction.atomic():
            for item in serializer.validated_data["answers"]:
                question = questions.get(item["question"])
                if question is None:
                    raise ValidationError({"answers": f"Question {item['question']} inconnue."})
                if question.kind == QuestionKind.FILE:
                    raise ValidationError({"answers": "Utilisez l'envoi de fichier pour cette question."})
                answer, _ = Answer.objects.get_or_create(attempt=attempt, question=question)
                if question.kind in (QuestionKind.SINGLE, QuestionKind.MULTIPLE):
                    ids = set(item.get("choices", []))
                    if not ids <= {c.pk for c in question.choices.all()}:
                        raise ValidationError({"answers": f"Choix invalide pour la question {question.pk}."})
                    if question.kind == QuestionKind.SINGLE and len(ids) > 1:
                        raise ValidationError({"answers": f"Un seul choix possible pour la question {question.pk}."})
                    answer.selected_choices.set(ids)
                else:
                    answer.text = item.get("text", "")
                    answer.save(update_fields=["text", "updated_at"])
        return Response({"saved": len(serializer.validated_data["answers"])})


class UploadAnswerFileView(APIView):
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def post(self, request, pk):
        attempt = own_attempt(request, pk)
        if not services.can_edit_answers(attempt):
            return deny({"code": "attempt_closed", "detail": "Cette tentative est terminée."}, 409)
        question = attempt.assessment.questions.filter(pk=request.data.get("question") or 0, kind=QuestionKind.FILE).first()
        if question is None:
            raise ValidationError({"question": "Question d'envoi de fichier introuvable."})
        upload = request.FILES.get("file")
        if upload is None:
            raise ValidationError({"file": "Ce champ est obligatoire."})
        check_student_upload(upload)
        answer, _ = Answer.objects.get_or_create(attempt=attempt, question=question)
        if answer.file:
            answer.file.delete(save=False)
        answer.file = upload
        answer.original_name = os.path.basename(upload.name)[:255]
        answer.save()
        return Response({"answer_id": answer.pk, "original_name": answer.original_name}, status=201)


class SubmitAttemptView(APIView):
    def post(self, request, pk):
        attempt = own_attempt(request, pk)
        if attempt.status == AttemptStatus.IN_PROGRESS:
            services.submit_attempt(attempt)
        attempt.refresh_from_db()
        return Response(attempt_payload(attempt))


class AnswerLinkView(APIView):
    """Lien signé temporaire vers le fichier d'une réponse (propriétaire ou équipe pédagogique)."""

    def get(self, request, pk):
        answer = get_object_or_404(Answer.objects.select_related("attempt__assessment__course"), pk=pk)
        if not answer.file or not can_read_answer_file(request.user, answer):
            return deny({"detail": "Accès refusé."}, 403)
        from django.conf import settings

        return Response({"url": f"/api/answer-files/{make_answer_token(answer, request.user)}/", "expires_in": settings.FILE_LINK_MAX_AGE})


class MyAttemptsView(ListAPIView):
    def get_queryset(self):
        return Attempt.objects.filter(user=self.request.user).select_related("assessment__course").order_by("-started_at", "-id")

    def list(self, request, *args, **kwargs):
        page = self.paginate_queryset(self.get_queryset())
        data = [
            {
                "id": a.pk, "number": a.number, "status": a.status, "started_at": a.started_at,
                "submitted_at": a.submitted_at, "score_percent": a.score_percent, "passed": a.passed,
                "assessment": {"id": a.assessment_id, "title": a.assessment.title, "kind": a.assessment.kind},
                "course": {"id": a.assessment.course_id, "slug": a.assessment.course.slug, "title": a.assessment.course.title},
            }
            for a in page
        ]
        return self.get_paginated_response(data)


# ============================================================ Tableau de bord, gamification
def xp_summary(user):
    stats = services.stats_for(user)
    low, high = services.level_bounds(stats.level)
    return {"total": stats.total_xp, "level": stats.level, "level_start": low, "next_level_at": high,
            "percent_to_next": int((stats.total_xp - low) * 100 / (high - low))}


class DashboardView(APIView):
    def get(self, request):
        user = request.user
        enrollments = list(
            Enrollment.objects.filter(user=user, course__status=CourseStatus.PUBLISHED)
            .select_related("course__category__school", "course__instructor").order_by("-enrolled_at")[:50]
        )
        courses, in_progress, modules_completed = [], [], 0
        completed_ids = set(CourseCompletion.objects.filter(user=user).values_list("course_id", flat=True))
        for enrollment in enrollments:
            course = enrollment.course
            progress = services.course_progress(user, course)
            modules_completed += sum(1 for m in progress["modules"] if m["completed"])
            entry = {"id": course.pk, "slug": course.slug, "title": course.title, "percent": progress["percent"],
                     "completed": course.pk in completed_ids or progress["completed"],
                     "next_lesson_id": progress["next_lesson_id"]}
            courses.append(entry)
            if not entry["completed"]:
                in_progress.append(entry)

        last = (
            LessonProgress.objects.filter(user=user).select_related("lesson__chapter__module__course")
            .order_by("-last_viewed_at").first()
        )
        continue_with = None
        if last is not None:
            course = last.lesson.chapter.module.course
            nxt = services.course_progress(user, course)["next_lesson_id"] or last.lesson_id
            continue_with = {"course_slug": course.slug, "course_title": course.title, "lesson_id": nxt}

        enrolled_ids = {c["id"] for c in courses}
        schools = {e.course.category.school_id for e in enrollments}
        base = published_with_counts().exclude(pk__in=enrolled_ids).exclude(instructor=user).select_related("category__school", "instructor")
        recommended = list(base.filter(category__school_id__in=schools).order_by("-enrollments_count", "-id")[:6]) if schools else []
        if len(recommended) < 6:
            more = base.exclude(pk__in=[c.pk for c in recommended]).order_by("-enrollments_count", "-id")[: 6 - len(recommended)]
            recommended += list(more)
        ctx = user_context(request)
        return Response({
            "greeting_name": user.first_name,
            "xp": xp_summary(user),
            "courses_enrolled": len(courses),
            "courses_completed": len(completed_ids),
            "modules_completed": modules_completed,
            "lessons_completed": LessonProgress.objects.filter(user=user, completed_at__isnull=False).count(),
            "in_progress": in_progress,
            "last_lesson": None if last is None else {"lesson_id": last.lesson_id, "title": last.lesson.title, "viewed_at": last.last_viewed_at},
            "continue": continue_with,
            "recommended": CatalogCourseListSerializer(recommended, many=True, context=ctx).data,
            "notifications_unread": Notification.objects.filter(user=user, is_read=False).count(),
            "badges_count": UserBadge.objects.filter(user=user).count(),
            "certificates_count": user.certificates.count(),
        })


class GamificationView(APIView):
    def get(self, request):
        user = request.user
        earned = {ub.badge_id: ub.awarded_at for ub in UserBadge.objects.filter(user=user)}
        badges = [
            {"id": b.pk, "code": b.code, "name": b.name, "description": b.description, "icon": b.icon,
             "xp_reward": b.xp_reward, "earned": b.pk in earned, "awarded_at": earned.get(b.pk)}
            for b in Badge.objects.filter(Q(is_active=True) | Q(pk__in=earned.keys())).order_by("id")
        ]
        return Response({"xp": xp_summary(user), "show_in_leaderboard": user.show_in_leaderboard, "badges": badges})


class LeaderboardView(APIView):
    """Classement : seuls les étudiants qui l'ont accepté (profil › show_in_leaderboard) y figurent."""

    def get(self, request):
        period = request.query_params.get("period", "all")
        try:
            limit = max(1, min(int(request.query_params.get("limit", 20)), 100))
        except ValueError:
            limit = 20
        optin = User.objects.filter(role=Role.ETUDIANT, is_active=True, show_in_leaderboard=True)
        if period in ("week", "month"):
            since = timezone.now() - timedelta(days=7 if period == "week" else 30)
            qs = optin.annotate(xp=Sum("xp_events__amount", filter=Q(xp_events__created_at__gte=since)))
        else:
            period = "all"
            qs = optin.annotate(xp=F("stats__total_xp"))
        qs = qs.filter(xp__gt=0).annotate(level=F("stats__level")).order_by("-xp", "id")
        entries = []
        for rank, u in enumerate(qs[:limit], start=1):
            last = (u.last_name or "")[:1]
            entries.append({
                "rank": rank, "display_name": f"{u.first_name} {last}." if last else u.first_name,
                "avatar": request.build_absolute_uri(u.avatar.url) if u.avatar else None,
                "level": u.level, "xp": u.xp,
            })
        me = request.user
        if period == "all":
            my_xp = UserStats.objects.filter(user=me).values_list("total_xp", flat=True).first() or 0
        else:
            my_xp = XPEvent.objects.filter(user=me, created_at__gte=since).aggregate(t=Sum("amount"))["t"] or 0
        my_rank = None
        if me.show_in_leaderboard and me.role == Role.ETUDIANT and my_xp > 0:
            better = qs.filter(xp__gt=my_xp).count()
            my_rank = better + 1
        return Response({"period": period, "entries": entries, "me": {"xp": my_xp, "rank": my_rank, "visible": me.show_in_leaderboard}})


class ChallengesView(APIView):
    def get(self, request):
        now = timezone.now()
        done = set(XPEvent.objects.filter(user=request.user, reason="CHALLENGE").values_list("ref_id", flat=True))
        data = []
        for c in Challenge.objects.filter(is_active=True, ends_at__gte=now):
            value = services.challenge_value(request.user, c) if c.starts_at <= now else 0
            data.append({
                "id": c.pk, "title": c.title, "description": c.description, "metric": c.metric, "target": c.target,
                "reward_xp": c.reward_xp, "starts_at": c.starts_at, "ends_at": c.ends_at,
                "progress": min(value, c.target), "completed": c.pk in done, "started": c.starts_at <= now,
            })
        return Response(data)


# ============================================================ Notifications
class NotificationListView(ListAPIView):
    serializer_class = NotificationSerializer

    def get_queryset(self):
        qs = Notification.objects.filter(user=self.request.user)
        if self.request.query_params.get("unread") in ("1", "true"):
            qs = qs.filter(is_read=False)
        return qs

    def list(self, request, *args, **kwargs):
        response = super().list(request, *args, **kwargs)
        response.data["unread_count"] = Notification.objects.filter(user=request.user, is_read=False).count()
        return response


class NotificationReadView(APIView):
    def post(self, request, pk):
        updated = Notification.objects.filter(user=request.user, pk=pk).update(is_read=True)
        if not updated:
            return Response(status=404)
        return Response({"is_read": True})


class NotificationReadAllView(APIView):
    def post(self, request):
        count = Notification.objects.filter(user=request.user, is_read=False).update(is_read=True)
        return Response({"marked": count})


class NotificationSettingsView(APIView):
    def get(self, request):
        prefs, _ = NotificationSettings.objects.get_or_create(user=request.user)
        return Response(NotificationSettingsSerializer(prefs).data)

    def patch(self, request):
        prefs, _ = NotificationSettings.objects.get_or_create(user=request.user)
        serializer = NotificationSettingsSerializer(prefs, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)
