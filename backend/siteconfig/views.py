from datetime import timedelta

from django.db.models import Count, Q, Sum
from django.db.models.functions import TruncDate
from django.utils import timezone
from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.generics import ListAPIView
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import Role, User
from accounts.permissions import IsAdminRole
from audit.models import AuditLog
from audit.services import get_client_ip, log_action
from certificates.models import Certificate, CertificateStatus
from community.models import Report, ReportStatus
from courses.models import Course, CourseStatus, Enrollment
from courses.studio import require_confirm
from learning.models import Attempt, AttemptStatus, CourseCompletion, LessonProgress
from learning.services import notify
from moderation.models import Sanction, SanctionLevel
from payments.models import Transaction, TransactionStatus

from .models import ContactMessage, FaqItem, SiteSettings, Testimonial
from .serializers import (
    AdminSettingsSerializer, ContactCreateSerializer, ContactMessageSerializer, FaqSerializer, PublicFaqSerializer,
    PublicLegalSerializer, PublicSettingsSerializer, PublicTestimonialSerializer, TestimonialSerializer,
)

METHODS = ["get", "post", "patch", "delete", "head", "options"]


# ============================================================ Public
class PublicSettingsView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        return Response(PublicSettingsSerializer(SiteSettings.load(), context={"request": request}).data)


class PublicLegalView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        return Response(PublicLegalSerializer(SiteSettings.load()).data)


class PublicFaqView(ListAPIView):
    permission_classes = [AllowAny]
    serializer_class = PublicFaqSerializer
    pagination_class = None
    queryset = FaqItem.objects.filter(is_published=True)


class PublicTestimonialView(ListAPIView):
    permission_classes = [AllowAny]
    serializer_class = PublicTestimonialSerializer
    pagination_class = None
    queryset = Testimonial.objects.filter(is_published=True)


class ContactView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_scope = "contact"

    def post(self, request):
        serializer = ContactCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        if data.get("website"):  # robot : on fait semblant d'accepter, sans rien enregistrer
            return Response({"detail": "Message envoyé."}, status=201)
        message = ContactMessage.objects.create(
            name=data["name"], email=data["email"], subject=data["subject"], message=data["message"],
            ip_address=get_client_ip(request),
        )
        for admin in User.objects.filter(role__in=(Role.ADMIN, Role.SUPER_ADMIN), is_active=True):
            notify(admin, "ADMIN", "Nouveau message de contact", f"{message.name} : {message.subject}", f"/admin/contact/{message.pk}")
        return Response({"detail": "Message envoyé."}, status=201)


# ============================================================ Administration
class AdminSettingsView(APIView):
    permission_classes = [IsAdminRole]
    parser_classes = [JSONParser, MultiPartParser, FormParser]

    def get(self, request):
        return Response(AdminSettingsSerializer(SiteSettings.load(), context={"request": request}).data)

    def patch(self, request):
        settings_obj = SiteSettings.load()
        serializer = AdminSettingsSerializer(settings_obj, data=request.data, partial=True, context={"request": request})
        serializer.is_valid(raise_exception=True)
        serializer.save()
        log_action("settings.updated", request, target=settings_obj, metadata={"fields": sorted(serializer.validated_data.keys())})
        return Response(serializer.data)


class AdminFaqViewSet(viewsets.ModelViewSet):
    serializer_class = FaqSerializer
    permission_classes = [IsAdminRole]
    queryset = FaqItem.objects.all()
    pagination_class = None
    http_method_names = METHODS

    def destroy(self, request, *args, **kwargs):
        item = self.get_object()
        require_confirm(request)
        item.delete()
        return Response(status=204)


class AdminTestimonialViewSet(viewsets.ModelViewSet):
    serializer_class = TestimonialSerializer
    permission_classes = [IsAdminRole]
    queryset = Testimonial.objects.all()
    pagination_class = None
    http_method_names = METHODS

    def destroy(self, request, *args, **kwargs):
        item = self.get_object()
        require_confirm(request)
        item.delete()
        return Response(status=204)


class AdminContactMessageViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    serializer_class = ContactMessageSerializer
    permission_classes = [IsAdminRole]

    def get_queryset(self):
        qs = ContactMessage.objects.select_related("handled_by")
        handled = self.request.query_params.get("handled")
        if handled in ("true", "false"):
            qs = qs.filter(is_handled=handled == "true")
        return qs

    @action(detail=True, methods=["post"])
    def handle(self, request, pk=None):
        message = self.get_object()
        message.mark_handled(request.user)
        message.save(update_fields=["is_handled", "handled_by", "handled_at"])
        return Response(ContactMessageSerializer(message).data)


# ============================================================ Tableau de bord administrateur
def daily_counts(qs, field, since, days):
    rows = {r["d"]: r["n"] for r in qs.annotate(d=TruncDate(field)).values("d").annotate(n=Count("id")).order_by("d")}
    start = timezone.localtime(since).date()
    return [
        {"date": (start + timedelta(days=i)).isoformat(), "count": rows.get(start + timedelta(days=i), 0)}
        for i in range(days + 1)
    ]


def money(qs):
    return {r["currency"]: r["total"] for r in qs.values("currency").annotate(total=Sum("amount"))}


class AdminDashboardView(APIView):
    permission_classes = [IsAdminRole]

    def get(self, request):
        try:
            days = max(1, min(int(request.query_params.get("days", 30)), 365))
        except ValueError:
            days = 30
        now = timezone.now()
        since = now - timedelta(days=days)
        students = User.objects.filter(role=Role.ETUDIANT)
        confirmed = Transaction.objects.filter(status=TransactionStatus.CONFIRMED)

        active_ids = set(students.filter(last_login__gte=since).values_list("id", flat=True))
        active_ids |= set(
            LessonProgress.objects.filter(last_viewed_at__gte=since, user__role=Role.ETUDIANT).values_list("user_id", flat=True)
        )
        by_status = {r["status"]: r["n"] for r in Course.objects.values("status").annotate(n=Count("id"))}
        tx_status = {r["status"]: r["n"] for r in Transaction.objects.values("status").annotate(n=Count("id"))}

        recent = AuditLog.objects.all()[:10]
        return Response({
            "period_days": days,
            "totals": {
                "students": students.count(),
                "trainers": User.objects.filter(role=Role.FORMATEUR).count(),
                "courses": sum(by_status.values()),
                "courses_by_status": by_status,
                "enrollments": Enrollment.objects.count(),
                "active_students": len(active_ids),
                "completed_courses": CourseCompletion.objects.count(),
                "certificates": Certificate.objects.filter(status=CertificateStatus.VALID).count(),
                "transactions": sum(tx_status.values()),
                "transactions_by_status": tx_status,
                "confirmed_revenue": money(confirmed),
            },
            "period": {
                "new_students": students.filter(date_joined__gte=since).count(),
                "new_enrollments": Enrollment.objects.filter(enrolled_at__gte=since).count(),
                "confirmed_revenue": money(confirmed.filter(reviewed_at__gte=since)),
            },
            "pending": {
                "courses_to_review": by_status.get(CourseStatus.PENDING_REVIEW, 0),
                "payments_to_review": tx_status.get(TransactionStatus.PENDING, 0),
                "submissions_to_grade": Attempt.objects.filter(status=AttemptStatus.SUBMITTED).count(),
                "contact_messages": ContactMessage.objects.filter(is_handled=False).count(),
                "open_reports": Report.objects.filter(status=ReportStatus.OPEN).count(),
                "active_restrictions": sum(
                    1 for s in Sanction.objects.filter(lifted_at__isnull=True).exclude(level=SanctionLevel.WARNING)
                    .filter(Q(ends_at__isnull=True) | Q(ends_at__gt=now)).only("id")
                ),
            },
            "series": {
                "registrations": daily_counts(students.filter(date_joined__gte=since), "date_joined", since, days),
                "enrollments": daily_counts(Enrollment.objects.filter(enrolled_at__gte=since), "enrolled_at", since, days),
                "revenue": [
                    {"date": r["d"].isoformat(), "currency": r["currency"], "amount": r["total"]}
                    for r in confirmed.filter(reviewed_at__gte=since)
                    .annotate(d=TruncDate("reviewed_at")).values("d", "currency").annotate(total=Sum("amount")).order_by("d")
                ],
            },
            "recent_activity": [
                {"action": a.action, "actor": a.actor_email or None, "target": a.target_label or None, "at": a.created_at}
                for a in recent
            ],
        })
