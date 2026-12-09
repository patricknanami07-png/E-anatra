from datetime import datetime, timedelta

from django.db.models import Prefetch, Q
from django.utils import timezone
from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import User
from accounts.permissions import IsAdminRole
from audit.services import log_action
from courses.studio import require_confirm
from learning.services import notify

from . import services
from .files import make_proof_token
from .models import PaymentMethod, Plan, Subscription, SubscriptionStatus, Transaction, TransactionEvent, TransactionStatus
from .serializers import (
    AdminPaymentMethodSerializer, AdminPlanSerializer, AdminSubscriptionSerializer, AdminTransactionSerializer,
    ConfirmSerializer, ExtendSerializer, ReasonSerializer, SubscriptionGrantSerializer,
)

METHODS = ["get", "post", "patch", "delete", "head", "options"]


class AdminPaymentMethodViewSet(viewsets.ModelViewSet):
    serializer_class = AdminPaymentMethodSerializer
    permission_classes = [IsAdminRole]
    parser_classes = [MultiPartParser, FormParser, JSONParser]
    queryset = PaymentMethod.objects.all()
    pagination_class = None
    http_method_names = METHODS

    def perform_create(self, serializer):
        log_action("payment_method.created", self.request, target=serializer.save())

    def perform_update(self, serializer):
        log_action("payment_method.updated", self.request, target=serializer.save())

    def destroy(self, request, *args, **kwargs):
        method = self.get_object()
        require_confirm(request)
        if method.transactions.exists():
            raise ValidationError({"detail": "Des paiements utilisent ce moyen : désactivez-le plutôt que de le supprimer."})
        log_action("payment_method.deleted", request, target=method)
        method.delete()
        return Response(status=204)


class AdminPlanViewSet(viewsets.ModelViewSet):
    serializer_class = AdminPlanSerializer
    permission_classes = [IsAdminRole]
    queryset = Plan.objects.prefetch_related("schools")
    pagination_class = None
    http_method_names = METHODS

    def perform_create(self, serializer):
        log_action("plan.created", self.request, target=serializer.save())

    def perform_update(self, serializer):
        log_action("plan.updated", self.request, target=serializer.save())

    def destroy(self, request, *args, **kwargs):
        plan = self.get_object()
        require_confirm(request)
        if plan.transactions.exists() or plan.subscriptions.exists():
            raise ValidationError({"detail": "Cette offre a déjà été utilisée : désactivez-la plutôt que de la supprimer."})
        log_action("plan.deleted", request, target=plan)
        plan.delete()
        return Response(status=204)


def parse_date(value):
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return None


class AdminTransactionViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    serializer_class = AdminTransactionSerializer
    permission_classes = [IsAdminRole]

    def get_queryset(self):
        qs = Transaction.objects.select_related("user", "course", "plan", "reviewed_by", "refunded_by")
        if self.action == "retrieve":
            qs = qs.prefetch_related(Prefetch("events", queryset=TransactionEvent.objects.select_related("actor")))
        p = self.request.query_params
        if p.get("status") in TransactionStatus.values:
            qs = qs.filter(status=p["status"])
        if p.get("kind") == "course":
            qs = qs.filter(course__isnull=False)
        elif p.get("kind") == "plan":
            qs = qs.filter(plan__isnull=False)
        for key in ("user", "method"):
            if p.get(key, "").isdigit():
                qs = qs.filter(**{f"{key}_id": int(p[key])})
        q = p.get("q", "").strip()
        if q:
            qs = qs.filter(
                Q(reference__icontains=q) | Q(user__email__icontains=q) | Q(user__first_name__icontains=q)
                | Q(user__last_name__icontains=q) | Q(payer_phone__icontains=q) | Q(payer_name__icontains=q)
            )
        start, end = parse_date(p.get("date_from")), parse_date(p.get("date_to"))
        if start:
            qs = qs.filter(created_at__date__gte=start)
        if end:
            qs = qs.filter(created_at__date__lte=end)
        return qs.order_by("-created_at", "-id")

    def _answer(self, tx):
        tx = self.get_queryset().prefetch_related("events__actor").get(pk=tx.pk)
        return Response(AdminTransactionSerializer(tx, context=self.get_serializer_context()).data)

    @action(detail=True, methods=["post"])
    def confirm(self, request, pk=None):
        tx = self.get_object()
        data = ConfirmSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        services.confirm_transaction(tx, request.user, data.validated_data.get("received_amount"), request=request)
        return self._answer(tx)

    @action(detail=True, methods=["post"])
    def refuse(self, request, pk=None):
        tx = self.get_object()
        data = ReasonSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        services.refuse_transaction(tx, request.user, data.validated_data["reason"])
        log_action("payment.refused", request, target=tx, metadata={"reason": data.validated_data["reason"]})
        return self._answer(tx)

    @action(detail=True, methods=["post"])
    def refund(self, request, pk=None):
        tx = self.get_object()
        data = ReasonSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        services.refund_transaction(tx, request.user, data.validated_data["reason"])
        log_action("payment.refunded", request, target=tx, metadata={"reason": data.validated_data["reason"]})
        return self._answer(tx)

    @action(detail=True, methods=["get"], url_path="proof-link")
    def proof_link(self, request, pk=None):
        tx = self.get_object()
        if not tx.proof:
            raise ValidationError({"detail": "Aucune preuve enregistrée."})
        return Response({"url": f"/api/proof-files/{make_proof_token(tx, request.user)}/", "expires_in": 3600})


class AdminSubscriptionViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    serializer_class = AdminSubscriptionSerializer
    permission_classes = [IsAdminRole]

    def get_queryset(self):
        qs = Subscription.objects.select_related("user", "plan")
        p = self.request.query_params
        if p.get("status") in SubscriptionStatus.values:
            qs = qs.filter(status=p["status"])
        if p.get("user", "").isdigit():
            qs = qs.filter(user_id=int(p["user"]))
        return qs.order_by("-created_at", "-id")

    def _answer(self, sub):
        sub.refresh_from_db()
        return Response(AdminSubscriptionSerializer(sub, context=self.get_serializer_context()).data)

    def create(self, request):
        """Accorde un accès exceptionnel (abonnement offert) ; prolonge l'abonnement actif de la même offre."""
        data = SubscriptionGrantSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        v = data.validated_data
        user = User.objects.filter(pk=v["user"], is_active=True).first()
        if user is None:
            raise ValidationError({"user": "Utilisateur introuvable."})
        days = v.get("days") or v["plan"].duration_days
        sub, renewed = services.grant_subscription(user, v["plan"], days, request.user, v.get("reason") or "Accès exceptionnel")
        log_action("subscription.granted", request, target=sub, metadata={"days": days, "renewed": renewed})
        notify(user, "PAYMENT", "Accès Premium accordé", f"« {v['plan'].name} » : accès jusqu'au {sub.ends_at:%d/%m/%Y}.", "/profil/paiements")
        return Response(AdminSubscriptionSerializer(sub, context=self.get_serializer_context()).data, status=201)

    def _require_status(self, sub, *allowed):
        if sub.status not in allowed:
            raise ValidationError({"detail": f"Action impossible : l'abonnement est « {sub.get_status_display()} »."})

    @action(detail=True, methods=["post"])
    def suspend(self, request, pk=None):
        sub = self.get_object()
        self._require_status(sub, SubscriptionStatus.ACTIVE)
        sub.status, sub.suspended_at = SubscriptionStatus.SUSPENDED, timezone.now()
        sub.save(update_fields=["status", "suspended_at"])
        log_action("subscription.suspended", request, target=sub)
        notify(sub.user, "PAYMENT", "Abonnement suspendu", "Votre abonnement a été suspendu par l'administration.", "/profil/paiements")
        return self._answer(sub)

    @action(detail=True, methods=["post"])
    def resume(self, request, pk=None):
        sub = self.get_object()
        self._require_status(sub, SubscriptionStatus.SUSPENDED)
        now = timezone.now()
        sub.ends_at += now - (sub.suspended_at or now)  # la suspension ne consomme pas la durée payée
        sub.status, sub.suspended_at = SubscriptionStatus.ACTIVE, None
        sub.save(update_fields=["status", "suspended_at", "ends_at"])
        log_action("subscription.resumed", request, target=sub)
        notify(sub.user, "PAYMENT", "Abonnement rétabli", f"Votre accès est actif jusqu'au {sub.ends_at:%d/%m/%Y}.", "/profil/paiements")
        return self._answer(sub)

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        sub = self.get_object()
        self._require_status(sub, SubscriptionStatus.ACTIVE, SubscriptionStatus.SUSPENDED)
        sub.status, sub.ends_at = SubscriptionStatus.CANCELED, min(sub.ends_at, timezone.now())
        sub.save(update_fields=["status", "ends_at"])
        log_action("subscription.canceled", request, target=sub)
        notify(sub.user, "PAYMENT", "Abonnement résilié", "Votre accès Premium a été retiré.", "/profil/paiements")
        return self._answer(sub)

    @action(detail=True, methods=["post"])
    def extend(self, request, pk=None):
        sub = self.get_object()
        self._require_status(sub, SubscriptionStatus.ACTIVE, SubscriptionStatus.SUSPENDED, SubscriptionStatus.EXPIRED)
        days = ExtendSerializer(data=request.data)
        days.is_valid(raise_exception=True)
        sub.ends_at += timedelta(days=days.validated_data["days"])
        sub.reminder_sent_at = None
        if sub.status == SubscriptionStatus.EXPIRED and sub.ends_at > timezone.now():
            sub.status = SubscriptionStatus.ACTIVE
        sub.save(update_fields=["ends_at", "status", "reminder_sent_at"])
        log_action("subscription.extended", request, target=sub, metadata={"days": days.validated_data["days"]})
        return self._answer(sub)


class PaymentSummaryView(APIView):
    permission_classes = [IsAdminRole]

    def get(self, request):
        since = parse_date(request.query_params.get("since"))
        since_dt = timezone.make_aware(datetime.combine(since, datetime.min.time())) if since else None
        return Response(services.summary(since_dt))

