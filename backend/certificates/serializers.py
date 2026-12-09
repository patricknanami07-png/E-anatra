import re

from rest_framework import serializers

from learning.models import AssessmentKind

from .models import Certificate, CertificateCriteria, CertificateTemplate
from .services import verify_url

COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")


class MyCertificateSerializer(serializers.ModelSerializer):
    verify_url = serializers.SerializerMethodField()
    course = serializers.SerializerMethodField()

    class Meta:
        model = Certificate
        fields = ["identifier", "course", "course_title", "academy_name", "issued_at", "score_percent", "status", "verify_url"]

    def get_verify_url(self, obj):
        return verify_url(obj.identifier)

    def get_course(self, obj):
        return {"id": obj.course_id, "slug": obj.course.slug}


class AdminCertificateSerializer(MyCertificateSerializer):
    user = serializers.SerializerMethodField()
    revoked_by = serializers.SerializerMethodField()

    class Meta(MyCertificateSerializer.Meta):
        fields = ["id"] + MyCertificateSerializer.Meta.fields + ["user", "student_name", "revoked_at", "revoke_reason", "revoked_by"]

    def get_user(self, obj):
        return {"id": obj.user_id, "email": obj.user.email}

    def get_revoked_by(self, obj):
        return obj.revoked_by.full_name if obj.revoked_by else None


class TemplateSerializer(serializers.ModelSerializer):
    class Meta:
        model = CertificateTemplate
        fields = ["id", "name", "title", "subtitle", "signer_name", "signer_title", "footer_text", "primary_color", "is_default", "created_at"]
        read_only_fields = ["id", "created_at"]

    def validate_primary_color(self, value):
        if not COLOR_RE.match(value):
            raise serializers.ValidationError("Couleur au format #RRGGBB.")
        return value


class CriteriaSerializer(serializers.ModelSerializer):
    class Meta:
        model = CertificateCriteria
        fields = ["id", "course", "is_enabled", "required_modules", "min_average_percent", "final_exam", "template", "updated_at"]
        read_only_fields = ["id", "updated_at"]

    def validate_min_average_percent(self, value):
        if not 0 <= value <= 100:
            raise serializers.ValidationError("Entre 0 et 100.")
        return value

    def validate(self, attrs):
        course = attrs.get("course") or self.instance.course
        if self.instance is not None and "course" in attrs and attrs["course"] != self.instance.course:
            raise serializers.ValidationError({"course": "Les critères ne peuvent pas changer de formation."})
        for module in attrs.get("required_modules", []):
            if module.course_id != course.pk:
                raise serializers.ValidationError({"required_modules": "Un module n'appartient pas à la formation."})
        exam = attrs.get("final_exam")
        if exam is not None and (exam.course_id != course.pk or exam.kind != AssessmentKind.EXAM):
            raise serializers.ValidationError({"final_exam": "Choisissez un examen de cette formation."})
        return attrs

