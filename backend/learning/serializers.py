from django.db import transaction
from rest_framework import serializers

from courses.models import Module
from courses.services import assert_course_editable, courses_for, is_admin

from .models import (
    Assessment, Badge, Challenge, Choice, Notification, NotificationSettings, Question, QuestionKind,
)


# ------------------------------------------------------------------ Entrées étudiant
class AnswerItemSerializer(serializers.Serializer):
    question = serializers.IntegerField()
    choices = serializers.ListField(child=serializers.IntegerField(), required=False, allow_empty=True)
    text = serializers.CharField(required=False, allow_blank=True, max_length=10000)


class AnswersInputSerializer(serializers.Serializer):
    answers = AnswerItemSerializer(many=True)


class GradeItemSerializer(serializers.Serializer):
    question = serializers.IntegerField()
    points = serializers.DecimalField(max_digits=6, decimal_places=2)
    feedback = serializers.CharField(required=False, allow_blank=True, max_length=5000)


class GradeInputSerializer(serializers.Serializer):
    answers = GradeItemSerializer(many=True, required=False)
    feedback = serializers.CharField(required=False, allow_blank=True, max_length=5000)


# ------------------------------------------------------------------ Studio
def assert_assessment_editable(actor, assessment):
    assert_course_editable(actor, assessment.course)
    if assessment.attempts.exists():
        raise serializers.ValidationError(
            {"detail": "Des tentatives existent déjà : le contenu ne peut plus être modifié. Dépubliez l'évaluation et créez-en une nouvelle."}
        )


class StudioAssessmentSerializer(serializers.ModelSerializer):
    questions_count = serializers.IntegerField(read_only=True)
    attempts_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = Assessment
        fields = [
            "id", "course", "module", "kind", "title", "instructions", "time_limit_minutes", "pass_score",
            "max_attempts", "retake_delay_hours", "is_required", "is_published", "is_free",
            "correction_policy", "order", "created_at", "questions_count", "attempts_count",
        ]
        read_only_fields = ["id", "created_at"]

    def get_fields(self):
        fields = super().get_fields()
        actor = self.context["request"].user
        fields["course"].queryset = courses_for(actor)
        fields["module"].queryset = Module.objects.filter(course__in=courses_for(actor))
        if not is_admin(actor):
            fields["is_free"].read_only = True
        return fields

    def validate_pass_score(self, value):
        if not 0 <= value <= 100:
            raise serializers.ValidationError("Le seuil de réussite est compris entre 0 et 100.")
        return value

    def validate_time_limit_minutes(self, value):
        if value is not None and value < 1:
            raise serializers.ValidationError("La durée doit être d'au moins 1 minute.")
        return value

    def validate_max_attempts(self, value):
        if value is not None and value < 1:
            raise serializers.ValidationError("Au moins 1 tentative.")
        return value

    def validate(self, attrs):
        actor = self.context["request"].user
        course = attrs.get("course") or (self.instance.course if self.instance else None)
        if self.instance is not None and "course" in attrs and attrs["course"] != self.instance.course:
            raise serializers.ValidationError({"course": "L'évaluation ne peut pas changer de formation."})
        module = attrs.get("module", self.instance.module if self.instance else None)
        if module is not None and module.course_id != course.pk:
            raise serializers.ValidationError({"module": "Ce module n'appartient pas à la formation."})
        assert_course_editable(actor, course)
        return attrs


class ChoiceSerializer(serializers.ModelSerializer):
    class Meta:
        model = Choice
        fields = ["id", "text", "is_correct", "order"]
        read_only_fields = ["id"]


class StudioQuestionSerializer(serializers.ModelSerializer):
    choices = ChoiceSerializer(many=True, required=False)

    class Meta:
        model = Question
        fields = ["id", "assessment", "kind", "prompt", "points", "order", "explanation", "accepted_answers", "choices"]
        read_only_fields = ["id"]

    def get_fields(self):
        fields = super().get_fields()
        actor = self.context["request"].user
        fields["assessment"].queryset = Assessment.objects.filter(course__in=courses_for(actor))
        return fields

    def validate_points(self, value):
        if not 1 <= value <= 100:
            raise serializers.ValidationError("Les points sont compris entre 1 et 100.")
        return value

    def validate_accepted_answers(self, value):
        if not isinstance(value, list) or len(value) > 20 or any(not isinstance(v, str) or not v.strip() for v in value):
            raise serializers.ValidationError("Liste de réponses acceptées invalide (20 textes non vides maximum).")
        return value

    def validate(self, attrs):
        actor = self.context["request"].user
        assessment = attrs.get("assessment") or self.instance.assessment
        if self.instance is not None and "assessment" in attrs and attrs["assessment"] != self.instance.assessment:
            raise serializers.ValidationError({"assessment": "La question ne peut pas changer d'évaluation."})
        assert_assessment_editable(actor, assessment)

        kind = attrs.get("kind", self.instance.kind if self.instance else QuestionKind.SINGLE)
        if "choices" in attrs:
            choices = attrs["choices"]
        elif self.instance is not None:
            choices = [{"is_correct": c.is_correct} for c in self.instance.choices.all()]
        else:
            choices = []
        accepted = attrs.get("accepted_answers", self.instance.accepted_answers if self.instance else [])
        correct = sum(1 for c in choices if c.get("is_correct"))

        if kind in (QuestionKind.SINGLE, QuestionKind.MULTIPLE):
            if len(choices) < 2:
                raise serializers.ValidationError({"choices": "Au moins 2 choix sont nécessaires."})
            if kind == QuestionKind.SINGLE and correct != 1:
                raise serializers.ValidationError({"choices": "Un choix unique exige exactement 1 bonne réponse."})
            if kind == QuestionKind.MULTIPLE and correct < 1:
                raise serializers.ValidationError({"choices": "Indiquez au moins 1 bonne réponse."})
        elif choices:
            raise serializers.ValidationError({"choices": "Ce type de question n'a pas de choix."})
        if kind != QuestionKind.TEXT and accepted:
            raise serializers.ValidationError({"accepted_answers": "Réservé aux réponses courtes."})
        return attrs

    @staticmethod
    def _save_choices(question, choices):
        question.choices.all().delete()
        Choice.objects.bulk_create(
            [Choice(question=question, text=c["text"], is_correct=c.get("is_correct", False), order=c.get("order", i))
             for i, c in enumerate(choices)]
        )

    @transaction.atomic
    def create(self, validated_data):
        choices = validated_data.pop("choices", [])
        question = Question.objects.create(**validated_data)
        self._save_choices(question, choices)
        return question

    @transaction.atomic
    def update(self, instance, validated_data):
        choices = validated_data.pop("choices", None)
        for key, value in validated_data.items():
            setattr(instance, key, value)
        instance.save()
        if choices is not None:
            self._save_choices(instance, choices)
        elif instance.kind not in (QuestionKind.SINGLE, QuestionKind.MULTIPLE):
            instance.choices.all().delete()
        return instance


class AttemptListSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    number = serializers.IntegerField()
    status = serializers.CharField()
    submitted_at = serializers.DateTimeField()
    score_percent = serializers.DecimalField(max_digits=5, decimal_places=2)
    passed = serializers.BooleanField()
    assessment = serializers.SerializerMethodField()
    student = serializers.SerializerMethodField()

    def get_assessment(self, obj):
        return {"id": obj.assessment_id, "title": obj.assessment.title, "kind": obj.assessment.kind}

    def get_student(self, obj):
        return {"id": obj.user_id, "name": obj.user.full_name}


# ------------------------------------------------------------------ Notifications / administration
class NotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notification
        fields = ["id", "kind", "title", "message", "link", "is_read", "created_at"]
        read_only_fields = fields


class NotificationSettingsSerializer(serializers.ModelSerializer):
    class Meta:
        model = NotificationSettings
        fields = ["notify_grades", "notify_achievements", "notify_courses", "notify_community"]


class BadgeAdminSerializer(serializers.ModelSerializer):
    class Meta:
        model = Badge
        fields = ["id", "code", "name", "description", "icon", "xp_reward", "is_active"]
        read_only_fields = ["id", "code"]


class ChallengeSerializer(serializers.ModelSerializer):
    class Meta:
        model = Challenge
        fields = ["id", "title", "description", "metric", "target", "reward_xp", "starts_at", "ends_at", "is_active"]
        read_only_fields = ["id"]

    def validate(self, attrs):
        starts = attrs.get("starts_at", self.instance.starts_at if self.instance else None)
        ends = attrs.get("ends_at", self.instance.ends_at if self.instance else None)
        if starts and ends and ends <= starts:
            raise serializers.ValidationError({"ends_at": "La fin doit être postérieure au début."})
        if attrs.get("target", 1) < 1:
            raise serializers.ValidationError({"target": "L'objectif doit être d'au moins 1."})
        return attrs

