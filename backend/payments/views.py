import logging
import os

from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.generics import ListAPIView
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from . import services
from .files import check_proof, make_proof_token
from .models import PaymentMethod, Plan, Subscription, Transaction, TransactionStatus
from .providers import get_provider
from .serializers import (
    PublicPaymentMethodSerializer, PublicPlanSerializer, SubscriptionSerializer, TransactionCreateSerializer,
    TransactionSerializer,
)

logger = logging.getLogger(__name__)


class PaymentMethodListView(ListAPIView):
    """Page de paiement : toujours lue en base, donc toute modification de l'admin est immédiatement visible."""

    serializer_class = PublicPaymentMethodSerializer
    pagination_class = None

    def get_queryset(self):
        return PaymentMethod.objects.filter(is_active=True)


class PlanListView(ListAPIView):
    """Page publique « Tarifs et abonnements »."""

    serializer_class = PublicPlanSerializer
    permission_classes = [AllowAny]
    pagination_class = None

    def get_queryset(self):
        return Plan.objects.filter(is_active=True).prefetch_related("schools")


class MyTransactionViewSet(
    mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.CreateModelMixin, viewsets.GenericViewSet
):
    serializer_class = TransactionSerializer
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def get_throttles(self):
        if self.action in ("create", "proof"):
            self.throttle_scope = "payment_submit"
        return super().get_throttles()

    def get_queryset(self):
        qs = Transaction.objects.filter(user=self.request.user).select_related("course", "plan")
        status = self.request.query_params.get("status")
        if status in TransactionStatus.values:
            qs = qs.filter(status=status)
        return qs.order_by("-created_at", "-id")

    def create(self, request, *args, **kwargs):
        serializer = TransactionCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        tx = services.create_transaction(request.user, serializer.validated_data)
        return Response(TransactionSerializer(tx, context={"request": request}).data, status=201)

    @action(detail=True, methods=["post"])
    def proof(self, request, pk=None):
        tx = self.get_object()
        if tx.status != TransactionStatus.PENDING:
            raise ValidationError({"detail": "La preuve ne peut être modifiée que pour un paiement en attente."})
        upload = request.FILES.get("proof")
        if upload is None:
            raise ValidationError({"proof": "Ce champ est obligatoire."})
        check_proof(upload)
        if tx.proof:
            tx.proof.delete(save=False)
        tx.proof, tx.proof_original_name = upload, os.path.basename(upload.name)[:255]
        tx.save()
        services.add_event(tx, "PROOF_ADDED", request.user)
        return Response(TransactionSerializer(tx, context={"request": request}).data)

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        tx = services.cancel_transaction(self.get_object(), request.user)
        return Response(TransactionSerializer(tx, context={"request": request}).data)

    @action(detail=True, methods=["get"], url_path="proof-link")
    def proof_link(self, request, pk=None):
        tx = self.get_object()
        if not tx.proof:
            raise ValidationError({"detail": "Aucune preuve enregistrée."})
        return Response({"url": f"/api/proof-files/{make_proof_token(tx, request.user)}/", "expires_in": 3600})


class MySubscriptionsView(ListAPIView):
    serializer_class = SubscriptionSerializer
    pagination_class = None

    def get_queryset(self):
        return Subscription.objects.filter(user=self.request.user).select_related("plan")


class WebhookView(APIView):
    """Réception des notifications d'un prestataire de paiement (inactif tant qu'aucun prestataire n'est branché)."""

    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request, code):
        provider = get_provider(code)
        if provider is None or not provider.supports_webhooks:
            return Response(status=404)
        try:
            result = provider.parse_webhook(request)
        except PermissionError:
            return Response({"detail": "Signature invalide."}, status=403)
        tx = Transaction.objects.filter(pk=result.transaction_id, method__provider=code).first()
        if tx is None:
            return Response(status=404)
        if result.paid:
            if result.reference and not tx.reference:
                tx.reference = result.reference
                tx.save(update_fields=["reference"])
            services.confirm_transaction(tx, actor=None, received_amount=result.amount, source=f"webhook:{code}", request=request)
        else:
            services.add_event(tx, "WEBHOOK_FAILED", None, f"Échec signalé par {code}")
        return Response({"ok": True})
