import re

from django.utils import timezone
from rest_framework import serializers

from accounts.models import Role

from .models import ContactMessage, FaqItem, SiteSettings, Testimonial

LANGUAGES = {"fr", "en", "mg"}
SOCIAL_KEYS = {"facebook", "instagram", "youtube", "tiktok", "twitter", "linkedin", "whatsapp", "telegram"}
COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
SUPER_ADMIN_FIELDS = ("login_max_attempts", "login_lock_minutes", "registrations_open")
LEGAL_FIELDS = ("terms_of_service", "privacy_policy", "community_rules")


class PublicSettingsSerializer(serializers.ModelSerializer):
    class Meta:
        model = SiteSettings
        fields = [
            "academy_name", "slogan", "logo", "primary_color", "secondary_color", "contact_email",
            "contact_phone", "address", "social_links", "enabled_languages", "default_language", "registrations_open",
        ]


class PublicLegalSerializer(serializers.ModelSerializer):
    class Meta:
        model = SiteSettings
        fields = ["terms_of_service", "privacy_policy", "community_rules", "legal_updated_at"]


class AdminSettingsSerializer(serializers.ModelSerializer):
    class Meta:
        model = SiteSettings
        exclude = ["id"]
        read_only_fields = ["legal_updated_at", "updated_at"]

    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get("request")
        if request is not None and request.user.role != Role.SUPER_ADMIN:
            for name in SUPER_ADMIN_FIELDS:  # sécurité : réservée au Super administrateur
                fields[name].read_only = True
        return fields

    def validate_primary_color(self, value):
        if not COLOR_RE.match(value):
            raise serializers.ValidationError("Couleur au format #RRGGBB.")
        return value

    validate_secondary_color = validate_primary_color

    def validate_social_links(self, value):
        if not isinstance(value, dict):
            raise serializers.ValidationError("Objet attendu : {réseau: lien}.")
        for key, url in value.items():
            if key not in SOCIAL_KEYS:
                raise serializers.ValidationError(f"Réseau inconnu : {key}.")
            if not isinstance(url, str) or not re.match(r"^https?://", url) or len(url) > 300:
                raise serializers.ValidationError(f"Lien invalide pour {key} (http:// ou https:// requis).")
        return value

    def validate_enabled_languages(self, value):
        if not isinstance(value, list) or not value or not set(value) <= LANGUAGES:
            raise serializers.ValidationError("Choisissez parmi fr, en, mg (au moins une langue).")
        return list(dict.fromkeys(value))

    def validate_logo(self, value):
        if value and value.size > 2 * 1024 * 1024:
            raise serializers.ValidationError("Logo trop lourd (2 Mo maximum).")
        return value

    def validate_login_max_attempts(self, value):
        if not 3 <= value <= 20:
            raise serializers.ValidationError("Entre 3 et 20 tentatives.")
        return value

    def validate_login_lock_minutes(self, value):
        if not 1 <= value <= 1440:
            raise serializers.ValidationError("Entre 1 et 1440 minutes.")
        return value

    def validate(self, attrs):
        languages = attrs.get("enabled_languages", self.instance.enabled_languages if self.instance else ["fr"])
        default = attrs.get("default_language", self.instance.default_language if self.instance else "fr")
        if default not in languages:
            raise serializers.ValidationError({"default_language": "La langue par défaut doit faire partie des langues activées."})
        return attrs

    def update(self, instance, validated_data):
        if any(f in validated_data and validated_data[f] != getattr(instance, f) for f in LEGAL_FIELDS):
            validated_data["legal_updated_at"] = timezone.now()
        return super().update(instance, validated_data)


class FaqSerializer(serializers.ModelSerializer):
    class Meta:
        model = FaqItem
        fields = ["id", "question", "answer", "order", "is_published"]
        read_only_fields = ["id"]


class PublicFaqSerializer(serializers.ModelSerializer):
    class Meta:
        model = FaqItem
        fields = ["id", "question", "answer"]


class TestimonialSerializer(serializers.ModelSerializer):
    class Meta:
        model = Testimonial
        fields = ["id", "author_name", "author_role", "text", "course", "is_published", "order", "created_at"]
        read_only_fields = ["id", "created_at"]


class PublicTestimonialSerializer(serializers.ModelSerializer):
    class Meta:
        model = Testimonial
        fields = ["id", "author_name", "author_role", "text"]


class ContactCreateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=120)
    email = serializers.EmailField()
    subject = serializers.CharField(max_length=200)
    message = serializers.CharField(max_length=5000)
    website = serializers.CharField(required=False, allow_blank=True)  # piège à robots : doit rester vide


class ContactMessageSerializer(serializers.ModelSerializer):
    handled_by = serializers.SerializerMethodField()

    class Meta:
        model = ContactMessage
        fields = ["id", "name", "email", "subject", "message", "is_handled", "handled_by", "handled_at", "created_at"]

    def get_handled_by(self, obj):
        return obj.handled_by.full_name if obj.handled_by else None
