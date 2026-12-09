import os
import uuid

from django.conf import settings
from django.core.validators import FileExtensionValidator
from django.db import models
from django.db.models import Q
from django.db.models.signals import post_delete
from django.dispatch import receiver
from django.utils import timezone

from courses.models import Course, CourseAccessGrant, School
from courses.storage import get_private_storage


class MethodKind(models.TextChoices):
    MOBILE_MONEY = "MOBILE_MONEY", "Mobile Money"
    BANK_TRANSFER = "BANK_TRANSFER", "Virement bancaire"
    CARD = "CARD", "Carte bancaire"
    WALLET = "WALLET", "Portefeuille électronique"
    OTHER = "OTHER", "Autre"


class SubscriptionStatus(models.TextChoices):
    ACTIVE = "ACTIVE", "Actif"
    SUSPENDED = "SUSPENDED", "Suspendu"
    CANCELED = "CANCELED", "Résilié"
    EXPIRED = "EXPIRED", "Expiré"


class TransactionStatus(models.TextChoices):
    PENDING = "PENDING", "En attente de vérification"
    CONFIRMED = "CONFIRMED", "Confirmé"
    REFUSED = "REFUSED", "Refusé"
    REFUNDED = "REFUNDED", "Remboursé"
    CANCELED = "CANCELED", "Annulé"


class PaymentMethod(models.Model):
    """Moyen de paiement configurable par l'administration (affiché sur la page de paiement)."""

    name = models.CharField(max_length=120)
    kind = models.CharField(max_length=20, choices=MethodKind.choices, default=MethodKind.MOBILE_MONEY)
    provider = models.CharField(max_length=30, default="manual")
    beneficiary_name = models.CharField(max_length=150, blank=True)
    account_number = models.CharField(max_length=120, blank=True)
    instructions = models.TextField(blank=True)
    extra_info = models.TextField(blank=True)
    image = models.ImageField(
        upload_to="payment_methods/", blank=True,
        validators=[FileExtensionValidator(["jpg", "jpeg", "png", "webp"])],
    )
    internal_note = models.TextField(blank=True)  # jamais exposée aux étudiants
    is_active = models.BooleanField(default=True)
    order = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["order", "id"]

    def __str__(self):
        return self.name


class Plan(models.Model):
    """Offre d'abonnement : accès à toutes les formations Premium (ou à certaines écoles) pendant une durée."""

    name = models.CharField(max_length=120)
    description = models.TextField(blank=True)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    currency = models.CharField(max_length=3, default="MGA")
    duration_days = models.PositiveIntegerField()
    schools = models.ManyToManyField(School, blank=True, related_name="plans")
    is_active = models.BooleanField(default=True)
    order = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["order", "id"]

    def __str__(self):
        return self.name


class Subscription(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="subscriptions")
    plan = models.ForeignKey(Plan, on_delete=models.PROTECT, related_name="subscriptions")
    status = models.CharField(max_length=10, choices=SubscriptionStatus.choices, default=SubscriptionStatus.ACTIVE, db_index=True)
    started_at = models.DateTimeField(default=timezone.now)
    ends_at = models.DateTimeField()
    suspended_at = models.DateTimeField(null=True, blank=True)
    reminder_sent_at = models.DateTimeField(null=True, blank=True)
    granted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    reason = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    @property
    def is_active(self):
        return self.status == SubscriptionStatus.ACTIVE and self.ends_at > timezone.now()


def proof_upload_path(instance, filename):
    ext = os.path.splitext(filename)[1].lower()
    return f"proofs/{instance.user_id}/{uuid.uuid4().hex}{ext}"


class Transaction(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="transactions")
    course = models.ForeignKey(Course, null=True, blank=True, on_delete=models.PROTECT, related_name="transactions")
    plan = models.ForeignKey(Plan, null=True, blank=True, on_delete=models.PROTECT, related_name="transactions")
    amount = models.DecimalField(max_digits=10, decimal_places=2)  # fixé par le serveur, jamais par le client
    currency = models.CharField(max_length=3)
    method = models.ForeignKey(PaymentMethod, on_delete=models.PROTECT, related_name="transactions")
    method_name = models.CharField(max_length=120)
    reference = models.CharField(max_length=120, blank=True, db_index=True)
    payer_name = models.CharField(max_length=150, blank=True)
    payer_phone = models.CharField(max_length=40, blank=True)
    note = models.TextField(blank=True)
    proof = models.FileField(upload_to=proof_upload_path, storage=get_private_storage, max_length=255, blank=True)
    proof_original_name = models.CharField(max_length=255, blank=True)
    status = models.CharField(max_length=10, choices=TransactionStatus.choices, default=TransactionStatus.PENDING, db_index=True)
    refusal_reason = models.TextField(blank=True)
    received_amount = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    refund_reason = models.TextField(blank=True)
    refunded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    refunded_at = models.DateTimeField(null=True, blank=True)
    course_grant = models.OneToOneField(
        CourseAccessGrant, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    subscription = models.ForeignKey(
        Subscription, null=True, blank=True, on_delete=models.SET_NULL, related_name="transactions"
    )
    days_granted = models.PositiveIntegerField(default=0)
    is_renewal = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.CheckConstraint(
                condition=Q(course__isnull=False, plan__isnull=True) | Q(course__isnull=True, plan__isnull=False),
                name="transaction_course_xor_plan",
            ),
            models.UniqueConstraint(
                fields=["user", "course"], condition=Q(status="PENDING", course__isnull=False),
                name="uniq_pending_course_transaction",
            ),
            models.UniqueConstraint(
                fields=["user", "plan"], condition=Q(status="PENDING", plan__isnull=False),
                name="uniq_pending_plan_transaction",
            ),
        ]

    @property
    def target_label(self):
        return self.course.title if self.course_id else self.plan.name


@receiver(post_delete, sender=Transaction)
def delete_proof_file(sender, instance, **kwargs):
    if instance.proof:
        instance.proof.delete(save=False)


class TransactionEvent(models.Model):
    """Historique d'une transaction (qui a fait quoi, quand)."""

    transaction = models.ForeignKey(Transaction, on_delete=models.CASCADE, related_name="events")
    action = models.CharField(max_length=20)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    note = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]
