from rest_framework import serializers

from courses.models import Course, CourseStatus

from .files import check_proof
from .models import PaymentMethod, Plan, Subscription, Transaction, TransactionEvent


# ------------------------------------------------------------------ Public / étudiant
class PublicPaymentMethodSerializer(serializers.ModelSerializer):
    """Seulement ce dont l'étudiant a besoin pour payer. Aucune donnée interne."""

    class Meta:
        model = PaymentMethod
        fields = ["id", "name", "kind", "beneficiary_name", "account_number", "instructions", "extra_info", "image"]


class PublicPlanSerializer(serializers.ModelSerializer):
    schools = serializers.SerializerMethodField()

    class Meta:
        model = Plan
        fields = ["id", "name", "description", "price", "currency", "duration_days", "schools"]

    def get_schools(self, obj):
        return [{"slug": s.slug, "name": s.name} for s in obj.schools.all()]  # vide = toutes les écoles


class TransactionCreateSerializer(serializers.Serializer):
    course = serializers.PrimaryKeyRelatedField(queryset=Course.objects.filter(status=CourseStatus.PUBLISHED), required=False)
    plan = serializers.PrimaryKeyRelatedField(queryset=Plan.objects.all(), required=False)
    method = serializers.PrimaryKeyRelatedField(queryset=PaymentMethod.objects.filter(is_active=True))
    reference = serializers.CharField(required=False, allow_blank=True, max_length=120)
    payer_name = serializers.CharField(required=False, allow_blank=True, max_length=150)
    payer_phone = serializers.CharField(required=False, allow_blank=True, max_length=40)
    note = serializers.CharField(required=False, allow_blank=True, max_length=2000)
    proof = serializers.FileField(required=False)

    def validate(self, attrs):
        if ("course" in attrs) == ("plan" in attrs):
            raise serializers.ValidationError({"detail": "Indiquez soit une formation (course), soit une offre (plan)."})
        proof = attrs.get("proof")
        if proof is not None:
            check_proof(proof)
        if not (attrs.get("reference", "").strip() or proof):
            raise serializers.ValidationError({"reference": "Indiquez la référence du paiement ou joignez une preuve."})
        return attrs


class TransactionEventSerializer(serializers.ModelSerializer):
    actor = serializers.SerializerMethodField()

    class Meta:
        model = TransactionEvent
        fields = ["action", "actor", "note", "created_at"]

    def get_actor(self, obj):
        return obj.actor.full_name if obj.actor else None


class TransactionSerializer(serializers.ModelSerializer):
    """Vue de l'étudiant sur ses propres paiements."""

    course = serializers.SerializerMethodField()
    plan = serializers.SerializerMethodField()
    method = serializers.SerializerMethodField()
    has_proof = serializers.SerializerMethodField()

    class Meta:
        model = Transaction
        fields = [
            "id", "course", "plan", "amount", "currency", "method", "reference", "payer_name", "payer_phone",
            "note", "status", "refusal_reason", "is_renewal", "has_proof", "created_at", "reviewed_at",
        ]

    def get_course(self, obj):
        return {"id": obj.course_id, "slug": obj.course.slug, "title": obj.course.title} if obj.course_id else None

    def get_plan(self, obj):
        return {"id": obj.plan_id, "name": obj.plan.name} if obj.plan_id else None

    def get_method(self, obj):
        return {"id": obj.method_id, "name": obj.method_name}

    def get_has_proof(self, obj):
        return bool(obj.proof)


class SubscriptionSerializer(serializers.ModelSerializer):
    plan = serializers.SerializerMethodField()
    is_active = serializers.BooleanField(read_only=True)

    class Meta:
        model = Subscription
        fields = ["id", "plan", "status", "is_active", "started_at", "ends_at"]

    def get_plan(self, obj):
        return {"id": obj.plan_id, "name": obj.plan.name}


# ------------------------------------------------------------------ Administration
class AdminPaymentMethodSerializer(serializers.ModelSerializer):
    class Meta:
        model = PaymentMethod
        fields = [
            "id", "name", "kind", "provider", "beneficiary_name", "account_number", "instructions",
            "extra_info", "image", "internal_note", "is_active", "order", "created_at",
        ]
        read_only_fields = ["id", "created_at"]

    def validate_provider(self, value):
        from .providers import get_provider

        if get_provider(value) is None:
            raise serializers.ValidationError("Prestataire inconnu (voir payments/providers.py).")
        return value

    def validate_image(self, value):
        if value and value.size > 2 * 1024 * 1024:
            raise serializers.ValidationError("Image trop lourde (2 Mo maximum).")
        return value


class AdminPlanSerializer(serializers.ModelSerializer):
    class Meta:
        model = Plan
        fields = ["id", "name", "description", "price", "currency", "duration_days", "schools", "is_active", "order", "created_at"]
        read_only_fields = ["id", "created_at"]

    def validate_price(self, value):
        if value < 0:
            raise serializers.ValidationError("Le prix ne peut pas être négatif.")
        return value

    def validate_duration_days(self, value):
        if value < 1:
            raise serializers.ValidationError("La durée doit être d'au moins 1 jour.")
        return value


class AdminTransactionSerializer(TransactionSerializer):
    user = serializers.SerializerMethodField()
    reviewed_by = serializers.SerializerMethodField()
    refunded_by = serializers.SerializerMethodField()
    duplicate_reference = serializers.SerializerMethodField()
    events = TransactionEventSerializer(many=True, read_only=True)

    class Meta(TransactionSerializer.Meta):
        fields = TransactionSerializer.Meta.fields + [
            "user", "received_amount", "reviewed_by", "refund_reason", "refunded_at", "refunded_by",
            "days_granted", "duplicate_reference", "events",
        ]

    def get_user(self, obj):
        return {"id": obj.user_id, "name": obj.user.full_name, "email": obj.user.email}

    def get_reviewed_by(self, obj):
        return obj.reviewed_by.full_name if obj.reviewed_by else None

    def get_refunded_by(self, obj):
        return obj.refunded_by.full_name if obj.refunded_by else None

    def get_duplicate_reference(self, obj):
        if not obj.reference:
            return False
        return (
            Transaction.objects.filter(method_id=obj.method_id, reference__iexact=obj.reference)
            .exclude(pk=obj.pk).exclude(status__in=["REFUSED", "CANCELED"]).exists()
        )


class AdminSubscriptionSerializer(serializers.ModelSerializer):
    user = serializers.SerializerMethodField()
    plan = serializers.SerializerMethodField()
    is_active = serializers.BooleanField(read_only=True)

    class Meta:
        model = Subscription
        fields = ["id", "user", "plan", "status", "is_active", "started_at", "ends_at", "suspended_at", "reason", "created_at"]

    def get_user(self, obj):
        return {"id": obj.user_id, "name": obj.user.full_name, "email": obj.user.email}

    def get_plan(self, obj):
        return {"id": obj.plan_id, "name": obj.plan.name}


class SubscriptionGrantSerializer(serializers.Serializer):
    user = serializers.IntegerField()
    plan = serializers.PrimaryKeyRelatedField(queryset=Plan.objects.all())
    days = serializers.IntegerField(required=False, min_value=1, max_value=3650)
    reason = serializers.CharField(required=False, allow_blank=True, max_length=255)


class ConfirmSerializer(serializers.Serializer):
    received_amount = serializers.DecimalField(max_digits=10, decimal_places=2, required=False)


class ReasonSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=1000)


class ExtendSerializer(serializers.Serializer):
    days = serializers.IntegerField(min_value=1, max_value=3650)

