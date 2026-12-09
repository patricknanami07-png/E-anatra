from django.db.models import Count, Exists, OuterRef, Q
from django.utils import timezone
from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.generics import ListAPIView
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import Role, User
from accounts.permissions import IsAdminRole
from accounts.services import revoke_all_tokens
from audit.models import AuditLog
from audit.services import log_action
from certificates.models import Certificate
from courses.models import Enrollment
from learning.models import Attempt, CourseCompletion, LessonProgress
from learning.services import course_progress, stats_for
from payments.models import Subscription, SubscriptionStatus, Transaction, TransactionStatus

from . import services
from .models import Sanction, SanctionLevel
from .serializers import LiftSerializer, MySanctionSerializer, SanctionCreateSerializer, SanctionSerializer


# ============================================================ Étudiant
class MyRestrictionsView(APIView):
    def get(self, request):
        restrictions = [services.restriction_payload(s) for s in services.active_sanctions(request.user)]
        warnings = Sanction.objects.filter(user=request.user, level=SanctionLevel.WARNING).count()
        return Response({"restrictions": restrictions, "warnings": warnings})


class MySanctionsView(ListAPIView):
    serializer_class = MySanctionSerializer

    def get_queryset(self):
        return Sanction.objects.filter(user=self.request.user)


# ============================================================ Administration : sanctions
class AdminSanctionViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.CreateModelMixin, viewsets.GenericViewSet):
    serializer_class = SanctionSerializer
    permission_classes = [IsAdminRole]

    def get_queryset(self):
        qs = Sanction.objects.select_related("user", "issued_by", "lifted_by")
        p = self.request.query_params
        if p.get("user", "").isdigit():
            qs = qs.filter(user_id=int(p["user"]))
        if p.get("level") in SanctionLevel.values:
            qs = qs.filter(level=p["level"])
        if p.get("reason"):
            qs = qs.filter(reason=p["reason"])
        if p.get("active") in ("true", "false"):
            active = (
                Q(lifted_at__isnull=True) & ~Q(level=SanctionLevel.WARNING)
                & (Q(ends_at__isnull=True) | Q(ends_at__gt=timezone.now()))
            )
            qs = qs.filter(active) if p["active"] == "true" else qs.exclude(active)
        return qs

    def create(self, request):
        data = SanctionCreateSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        v = data.validated_data
        sanction = services.issue_sanction(
            request.user, v["user"], v["level"], v.get("scope", ""), v["reason"], v.get("details", ""),
            v.get("duration_days"), v["confirm"], request,
        )
        return Response(SanctionSerializer(sanction).data, status=201)

    @action(detail=True, methods=["post"])
    def lift(self, request, pk=None):
        data = LiftSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        sanction = services.lift_sanction(request.user, self.get_object(), data.validated_data["reason"], request)
        return Response(SanctionSerializer(sanction).data)


# ============================================================ Administration : « Gestion des étudiants »
def students_queryset():
    now = timezone.now()
    active = Sanction.objects.filter(user=OuterRef("pk"), lifted_at__isnull=True).exclude(level=SanctionLevel.WARNING).filter(
        Q(ends_at__isnull=True) | Q(ends_at__gt=now)
    )
    return (
        User.objects.filter(role=Role.ETUDIANT)
        .annotate(
            enrollments_n=Count("enrollments", distinct=True),
            completed_n=Count("course_completions", distinct=True),
            warnings_n=Count("sanctions", filter=Q(sanctions__level=SanctionLevel.WARNING), distinct=True),
            restricted=Exists(active),
            suspended=Exists(active.filter(scope="ACCOUNT")),
        )
    )


def student_row(u):
    return {
        "id": u.pk, "name": u.full_name, "email": u.email, "is_active": u.is_active, "date_joined": u.date_joined,
        "last_login": u.last_login, "enrollments": u.enrollments_n, "completed_courses": u.completed_n,
        "warnings": u.warnings_n, "restricted": u.restricted, "suspended": u.suspended,
    }


class AdminStudentViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    permission_classes = [IsAdminRole]

    def get_queryset(self):
        qs = students_queryset()
        p = self.request.query_params
        q = p.get("q", "").strip()
        if q:
            qs = qs.filter(Q(email__icontains=q) | Q(first_name__icontains=q) | Q(last_name__icontains=q))
        status = p.get("status")
        if status == "inactive":
            qs = qs.filter(is_active=False)
        elif status == "suspended":
            qs = qs.filter(suspended=True)
        elif status == "restricted":
            qs = qs.filter(restricted=True)
        elif status == "warned":
            qs = qs.filter(warnings_n__gt=0)
        elif status == "active":
            qs = qs.filter(is_active=True, restricted=False)
        return qs.order_by("-date_joined", "-id")

    def list(self, request, *args, **kwargs):
        page = self.paginate_queryset(self.get_queryset())
        return self.get_paginated_response([student_row(u) for u in page])

    def retrieve(self, request, *args, **kwargs):
        student = self.get_object()
        enrollments = Enrollment.objects.filter(user=student).select_related("course")[:30]
        progress = []
        for e in enrollments:
            p = course_progress(student, e.course)
            progress.append({"course": {"id": e.course_id, "slug": e.course.slug, "title": e.course.title},
                             "percent": p["percent"], "completed": p["completed"], "enrolled_at": e.enrolled_at})
        stats = stats_for(student)
        tx = Transaction.objects.filter(user=student)
        recent_lessons = LessonProgress.objects.filter(user=student).select_related("lesson__chapter__module__course").order_by("-last_viewed_at")[:10]
        recent_attempts = Attempt.objects.filter(user=student).select_related("assessment").order_by("-started_at")[:10]
        data = student_row(student)
        data.update({
            "preferred_language": student.preferred_language,
            "xp": {"total": stats.total_xp, "level": stats.level},
            "progress": progress,
            "certificates": Certificate.objects.filter(user=student).count(),
            "completed_courses_total": CourseCompletion.objects.filter(user=student).count(),
            "payments": {
                "confirmed": tx.filter(status=TransactionStatus.CONFIRMED).count(),
                "pending": tx.filter(status=TransactionStatus.PENDING).count(),
                "active_subscriptions": Subscription.objects.filter(
                    user=student, status=SubscriptionStatus.ACTIVE, ends_at__gt=timezone.now()
                ).count(),
            },
            "active_restrictions": [services.restriction_payload(s) for s in services.active_sanctions(student)],
            "sanctions": SanctionSerializer(Sanction.objects.filter(user=student).select_related("user", "issued_by", "lifted_by"), many=True).data,
            "recent_lessons": [
                {"lesson": lp.lesson.title, "course": lp.lesson.chapter.module.course.title, "viewed_at": lp.last_viewed_at, "completed": lp.completed_at is not None}
                for lp in recent_lessons
            ],
            "recent_attempts": [
                {"assessment": a.assessment.title, "status": a.status, "score_percent": a.score_percent, "passed": a.passed, "started_at": a.started_at}
                for a in recent_attempts
            ],
        })
        return Response(data)

    @action(detail=True, methods=["get"])
    def activity(self, request, pk=None):
        student = self.get_object()
        logs = AuditLog.objects.filter(Q(actor=student) | Q(actor_email=student.email))
        page = self.paginate_queryset(logs)
        return self.get_paginated_response([
            {"action": a.action, "ip_address": a.ip_address, "metadata": a.metadata, "at": a.created_at} for a in page
        ])

    @action(detail=True, methods=["post"], url_path="delete-account")
    def delete_account(self, request, pk=None):
        """Suppression = anonymisation : paiements, certificats et journaux sont conservés (obligations légales)."""
        student = self.get_object()
        if request.data.get("confirm") is not True:
            raise ValidationError({"confirm": "Confirmation requise (confirm: true)."})
        if Transaction.objects.filter(user=student, status=TransactionStatus.PENDING).exists():
            raise ValidationError({"detail": "Des paiements sont en attente de vérification : traitez-les avant la suppression."})
        reason = str(request.data.get("reason", "")).strip()
        if not reason:
            raise ValidationError({"reason": "Indiquez le motif."})
        log_action("student.account_deleted", request, target=student, metadata={"reason": reason})
        revoke_all_tokens(student)
        student.anonymize()
        return Response(status=204)
