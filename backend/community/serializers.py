from rest_framework import serializers

from courses.models import School
from courses.services import unique_slug

from .models import Group, ReactionKind, ReportReason


class PostInputSerializer(serializers.Serializer):
    group = serializers.SlugRelatedField(slug_field="slug", queryset=Group.objects.filter(is_active=True))
    title = serializers.CharField(required=False, allow_blank=True, max_length=200)
    body = serializers.CharField(max_length=5000)

    def validate_body(self, value):
        if not value.strip():
            raise serializers.ValidationError("Le message ne peut pas être vide.")
        return value.strip()


class PostUpdateSerializer(serializers.Serializer):
    title = serializers.CharField(required=False, allow_blank=True, max_length=200)
    body = serializers.CharField(required=False, max_length=5000)

    def validate_body(self, value):
        if not value.strip():
            raise serializers.ValidationError("Le message ne peut pas être vide.")
        return value.strip()


class CommentInputSerializer(serializers.Serializer):
    body = serializers.CharField(max_length=2000)
    parent = serializers.IntegerField(required=False, allow_null=True)

    def validate_body(self, value):
        if not value.strip():
            raise serializers.ValidationError("Le message ne peut pas être vide.")
        return value.strip()


class CommentUpdateSerializer(serializers.Serializer):
    body = serializers.CharField(max_length=2000)

    def validate_body(self, value):
        if not value.strip():
            raise serializers.ValidationError("Le message ne peut pas être vide.")
        return value.strip()


class ReactionInputSerializer(serializers.Serializer):
    kind = serializers.ChoiceField(choices=ReactionKind.choices, default=ReactionKind.LIKE)


class ReportInputSerializer(serializers.Serializer):
    reason = serializers.ChoiceField(choices=ReportReason.choices)
    details = serializers.CharField(required=False, allow_blank=True, max_length=1000)


class ReasonSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=1000)


class ResolveSerializer(serializers.Serializer):
    outcome = serializers.ChoiceField(choices=["dismissed", "action_taken"])
    note = serializers.CharField(required=False, allow_blank=True, max_length=1000)
    remove_content = serializers.BooleanField(required=False, default=False)


class ProfileSettingsSerializer(serializers.Serializer):
    show_full_name = serializers.BooleanField(required=False)
    show_bio = serializers.BooleanField(required=False)
    show_stats = serializers.BooleanField(required=False)


class AdminGroupSerializer(serializers.ModelSerializer):
    members_count = serializers.IntegerField(read_only=True)
    posts_count = serializers.IntegerField(read_only=True)
    school = serializers.PrimaryKeyRelatedField(queryset=School.objects.all(), required=False, allow_null=True)

    class Meta:
        model = Group
        fields = [
            "id", "name", "slug", "description", "school", "visibility", "who_can_post", "is_active", "order",
            "members_count", "posts_count", "created_at",
        ]
        read_only_fields = ["id", "slug", "created_at"]

    def create(self, validated_data):
        validated_data["slug"] = unique_slug(Group, validated_data["name"])
        return super().create(validated_data)
