from rest_framework import serializers

from accounts.models import Role, User

from .models import Sanction, SanctionLevel, SanctionReason, SanctionScope


class SanctionCreateSerializer(serializers.Serializer):
    user = serializers.PrimaryKeyRelatedField(queryset=User.objects.filter(role=Role.ETUDIANT))
    level = serializers.ChoiceField(choices=SanctionLevel.choices)
    scope = serializers.ChoiceField(choices=SanctionScope.choices, required=False, allow_blank=True)
    reason = serializers.ChoiceField(choices=SanctionReason.choices)
    details = serializers.CharField(required=False, allow_blank=True, max_length=3000)
    duration_days = serializers.IntegerField(required=False, min_value=1, max_value=365)
    confirm = serializers.BooleanField(required=False, default=False)


class LiftSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=1000)


class SanctionSerializer(serializers.ModelSerializer):
    user = serializers.SerializerMethodField()
    issued_by = serializers.SerializerMethodField()
    lifted_by = serializers.SerializerMethodField()
    reason_label = serializers.CharField(source="get_reason_display", read_only=True)
    level_label = serializers.CharField(source="get_level_display", read_only=True)
    duration_days = serializers.SerializerMethodField()
    is_active = serializers.BooleanField(read_only=True)

    class Meta:
        model = Sanction
        fields = [
            "id", "user", "level", "level_label", "scope", "reason", "reason_label", "details", "starts_at", "ends_at",
            "duration_days", "is_active", "issued_by", "created_at", "lifted_at", "lifted_by", "lift_reason",
        ]

    def get_user(self, obj):
        return {"id": obj.user_id, "name": obj.user.full_name, "email": obj.user.email}

    def get_issued_by(self, obj):
        return obj.issued_by.full_name if obj.issued_by else None

    def get_lifted_by(self, obj):
        return obj.lifted_by.full_name if obj.lifted_by else None

    def get_duration_days(self, obj):
        return round((obj.ends_at - obj.starts_at).total_seconds() / 86400) if obj.ends_at else None


class MySanctionSerializer(serializers.ModelSerializer):
    """Ce que voit l'étudiant : jamais les notes internes ni l'identité de l'administrateur."""

    reason_label = serializers.CharField(source="get_reason_display", read_only=True)
    level_label = serializers.CharField(source="get_level_display", read_only=True)
    is_active = serializers.BooleanField(read_only=True)

    class Meta:
        model = Sanction
        fields = ["id", "level", "level_label", "scope", "reason_label", "created_at", "ends_at", "is_active", "lifted_at"]
