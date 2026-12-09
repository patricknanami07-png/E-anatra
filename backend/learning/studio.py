from django.db.models import Count, Max, Q
from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.generics import ListAPIView, get_object_or_404
from rest_framework.parsers import JSONParser
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import IsAdminRole, IsFormateurOrAdmin
from audit.services import log_action
from courses.models import Enrollment, Lesson
from courses.services import courses_for, is_admin
from courses.studio import require_confirm

from . import services
from .models import (
    Assessment, Attempt, AttemptStatus, Badge, Challenge, CourseCompletion, LessonProgress, Question,
)
from .payloads import attempt_payload
from .serializers import (
    AttemptListSerializer, BadgeAdminSerializer, ChallengeSerializer, GradeInputSerializer,
    StudioAssessmentSerializer, StudioQuestionSerializer, assert_assessment_editable,
)

METHODS = ["get", "post", "patch", "delete", "head", "options"]


class StudioAssessmentViewSet(viewsets.ModelViewSet):
    serializer_class = StudioAssessmentSerializer
    permission_classes = [IsFormateurOrAdmin]
    parser_classes = [JSONParser]
    http_method_names = METHODS

    def get_queryset(self):
        qs = Assessment.objects.annotate(
            questions_count=Count("questions", distinct=True), attempts_count=Count("attempts", distinct=True)
        ).select_related("course")
        if not is_admin(self.request.user):
            qs = qs.filter(course__instructor=self.request.user)
        course = self.request.query_params.get("course", "")
        if course.isdigit():
            qs = qs.filter(course_id=int(course))
        return qs.order_by("course_id", "order", "id")

    def perform_destroy(self, instance):
        assert_assessment_editable(self.request.user, instance)
        instance.delete()


class StudioQuestionViewSet(viewsets.ModelViewSet):
    serializer_class = StudioQuestionSerializer
    permission_classes = [IsFormateurOrAdmin]
    parser_classes = [JSONParser]
    http_method_names = METHODS

    def get_queryset(self):
        qs = Question.objects.select_related("assessment__course").prefetch_related("choices")
        if not is_admin(self.request.user):
            qs = qs.filter(assessment__course__instructor=self.request.user)
        assessment = self.request.query_params.get("assessment", "")
        if assessment.isdigit():
            qs = qs.filter(assessment_id=int(assessment))
        return qs.order_by("assessment_id", "order", "id")

    def perform_destroy(self, instance):
        assert_assessment_editable(self.request.user, instance.assessment)
        instance.delete()


class StudioAttemptViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Travaux et examens des étudiants inscrits aux formations du formateur (toutes pour un admin)."""

    permission_classes = [IsFormateurOrAdmin]
    serializer_class = AttemptListSerializer

    def get_queryset(self):
        qs = Attempt.objects.select_related("assessment__course", "user")
        if not is_admin(self.request.user):
            qs = qs.filter(assessment__course__instructor=self.request.user)
        p = self.request.query_params
        status = p.get("status")
        if status in AttemptStatus.values:
            qs = qs.filter(status=status)
        elif self.action == "list":
            qs = qs.exclude(status=AttemptStatus.IN_PROGRESS)
        for key, lookup in (("assessment", "assessment_id"), ("user", "user_id"), ("course", "assessment__course_id")):
            if p.get(key, "").isdigit():
                qs = qs.filter(**{lookup: int(p[key])})
        return qs.order_by("-submitted_at", "-id")

    def retrieve(self, request, *args, **kwargs):
        return Response(attempt_payload(self.get_object(), staff=True))

    @action(detail=True, methods=["post"])
    def grade(self, request, pk=None):
        attempt = self.get_object()
        if attempt.status == AttemptStatus.IN_PROGRESS:
            from rest_framework.exceptions import ValidationError

            raise ValidationError({"detail": "La tentative n'est pas encore soumise."})
        serializer = GradeInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        services.apply_manual_grades(attempt, data.get("answers", []), data.get("feedback"), request.user)
        log_action("attempt.graded", request, target=attempt, metadata={"score_percent": str(attempt.score_percent)})
        attempt.refresh_from_db()
        return Response(attempt_payload(attempt, staff=True))


def _scoped_course(request, pk):
    return get_object_or_404(courses_for(request.user), pk=pk)


class CourseStudentsView(ListAPIView):
    """Étudiants inscrits à une formation du formateur, avec leur progression."""

    permission_classes = [IsFormateurOrAdmin]

    def list(self, request, pk):
        course = _scoped_course(request, pk)
        total = Lesson.objects.filter(chapter__module__course=course).count()
        enrollments = Enrollment.objects.filter(course=course).select_related("user").order_by("-enrolled_at", "-id")
        page = self.paginate_queryset(enrollments)
        user_ids = [e.user_id for e in page]
        done = dict(
            LessonProgress.objects.filter(
                user_id__in=user_ids, lesson__chapter__module__course=course, completed_at__isnull=False
            ).values_list("user_id").annotate(n=Count("id"))
        )
        activity = dict(
            LessonProgress.objects.filter(user_id__in=user_ids, lesson__chapter__module__course=course)
            .values_list("user_id").annotate(last=Max("last_viewed_at"))
        )
        completed = set(CourseCompletion.objects.filter(course=course, user_id__in=user_ids).values_list("user_id", flat=True))
        best = {}
        for uid, aid, pct in Attempt.objects.filter(
            assessment__course=course, user_id__in=user_ids, score_percent__isnull=False
        ).values_list("user_id", "assessment_id", "score_percent"):
            best[(uid, aid)] = max(best.get((uid, aid), 0), pct)
        rows = []
        for e in page:
            scores = [v for (uid, _), v in best.items() if uid == e.user_id]
            rows.append({
                "user": {"id": e.user_id, "name": e.user.full_name}, "enrolled_at": e.enrolled_at,
                "completed_lessons": done.get(e.user_id, 0), "total_lessons": total,
                "percent": int(done.get(e.user_id, 0) * 100 / total) if total else 0,
                "last_activity": activity.get(e.user_id), "completed": e.user_id in completed,
                "average_score_percent": round(float(sum(scores) / len(scores)), 2) if scores else None,
            })
        return self.get_paginated_response(rows)


class CourseStatsView(APIView):
    permission_classes = [IsFormateurOrAdmin]

    def get(self, request, pk):
        course = _scoped_course(request, pk)
        total = Lesson.objects.filter(chapter__module__course=course).count()
        enrolled = Enrollment.objects.filter(course=course).count()
        done = LessonProgress.objects.filter(
            lesson__chapter__module__course=course, completed_at__isnull=False,
            user__enrollments__course=course,
        ).count()
        assessments = []
        for a in course.assessments.annotate(
            attempts_n=Count("attempts", distinct=True),
            graded_n=Count("attempts", filter=Q(attempts__status=AttemptStatus.GRADED), distinct=True),
            pending_n=Count("attempts", filter=Q(attempts__status=AttemptStatus.SUBMITTED), distinct=True),
            passed_n=Count("attempts", filter=Q(attempts__passed=True), distinct=True),
        ):
            avg = Attempt.objects.filter(assessment=a, score_percent__isnull=False).values_list("score_percent", flat=True)
            avg = list(avg)
            assessments.append({
                "id": a.pk, "title": a.title, "kind": a.kind, "attempts": a.attempts_n, "graded": a.graded_n,
                "pending_grading": a.pending_n, "passed_attempts": a.passed_n,
                "pass_rate_percent": round(a.passed_n * 100 / a.graded_n, 1) if a.graded_n else None,
                "average_score_percent": round(float(sum(avg) / len(avg)), 2) if avg else None,
            })
        return Response({
            "course": {"id": course.pk, "title": course.title, "status": course.status},
            "enrollments": enrolled, "completions": CourseCompletion.objects.filter(course=course).count(),
            "completion_rate_percent": round(CourseCompletion.objects.filter(course=course).count() * 100 / enrolled, 1) if enrolled else None,
            "average_progress_percent": round(done * 100 / (enrolled * total), 1) if enrolled and total else None,
            "assessments": assessments,
        })


# ============================================================ Administration : badges et défis
class AdminBadgeViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.UpdateModelMixin, viewsets.GenericViewSet):
    """Les règles d'attribution sont dans le code ; l'admin règle noms, icônes, récompenses XP et activation."""

    serializer_class = BadgeAdminSerializer
    permission_classes = [IsAdminRole]
    queryset = Badge.objects.order_by("id")
    pagination_class = None
    http_method_names = ["get", "patch", "head", "options"]

    def perform_update(self, serializer):
        log_action("badge.updated", self.request, target=serializer.save())


class AdminChallengeViewSet(viewsets.ModelViewSet):
    serializer_class = ChallengeSerializer
    permission_classes = [IsAdminRole]
    queryset = Challenge.objects.all()
    http_method_names = METHODS

    def perform_create(self, serializer):
        log_action("challenge.created", self.request, target=serializer.save())

    def perform_update(self, serializer):
        log_action("challenge.updated", self.request, target=serializer.save())

    def destroy(self, request, *args, **kwargs):
        challenge = self.get_object()
        require_confirm(request)
        log_action("challenge.deleted", request, target=challenge)
        challenge.delete()
        return Response(status=204)

