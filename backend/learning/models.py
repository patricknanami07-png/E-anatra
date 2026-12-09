import os
import uuid

from django.conf import settings
from django.db import models
from django.db.models.signals import post_delete
from django.dispatch import receiver
from django.utils import timezone

from courses.models import Course, Lesson, Module
from courses.storage import get_private_storage


class AssessmentKind(models.TextChoices):
    QUIZ = "QUIZ", "Quiz"
    EXERCISE = "EXERCISE", "Exercice"
    EXAM = "EXAM", "Examen"


class QuestionKind(models.TextChoices):
    SINGLE = "SINGLE", "Choix unique"
    MULTIPLE = "MULTIPLE", "Choix multiples"
    TEXT = "TEXT", "Réponse courte"
    OPEN = "OPEN", "Réponse rédigée"
    FILE = "FILE", "Envoi de fichier"


class CorrectionPolicy(models.TextChoices):
    NONE = "NONE", "Jamais"
    AFTER_SUBMIT = "AFTER_SUBMIT", "Dès la correction"
    AFTER_PASS = "AFTER_PASS", "Seulement après réussite"


class AttemptStatus(models.TextChoices):
    IN_PROGRESS = "IN_PROGRESS", "En cours"
    SUBMITTED = "SUBMITTED", "En attente de correction"
    GRADED = "GRADED", "Corrigée"


class ChallengeMetric(models.TextChoices):
    LESSONS_COMPLETED = "LESSONS_COMPLETED", "Leçons terminées"
    ASSESSMENTS_PASSED = "ASSESSMENTS_PASSED", "Évaluations réussies"
    XP_EARNED = "XP_EARNED", "XP gagnés"


class NotificationKind(models.TextChoices):
    GRADE = "GRADE", "Résultats"
    ACHIEVEMENT = "ACHIEVEMENT", "Récompenses"
    COURSE = "COURSE", "Formations"
    ADMIN = "ADMIN", "Administration"
    PAYMENT = "PAYMENT", "Paiements"
    COMMUNITY = "COMMUNITY", "Communauté"


# ------------------------------------------------------------------ Progression
class LessonProgress(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="lesson_progress")
    lesson = models.ForeignKey(Lesson, on_delete=models.CASCADE, related_name="progress")
    first_viewed_at = models.DateTimeField(auto_now_add=True)
    last_viewed_at = models.DateTimeField(default=timezone.now)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "lesson"], name="uniq_lesson_progress")]


class CourseCompletion(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="course_completions")
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name="completions")
    completed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "course"], name="uniq_course_completion")]


# ------------------------------------------------------------------ Évaluations
class Assessment(models.Model):
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name="assessments")
    module = models.ForeignKey(Module, null=True, blank=True, on_delete=models.CASCADE, related_name="assessments")
    kind = models.CharField(max_length=10, choices=AssessmentKind.choices, default=AssessmentKind.QUIZ)
    title = models.CharField(max_length=200)
    instructions = models.TextField(blank=True)
    time_limit_minutes = models.PositiveIntegerField(null=True, blank=True)
    pass_score = models.PositiveSmallIntegerField(default=70)
    max_attempts = models.PositiveSmallIntegerField(null=True, blank=True)
    retake_delay_hours = models.PositiveIntegerField(default=0)
    is_required = models.BooleanField(default=False)
    is_published = models.BooleanField(default=False)
    is_free = models.BooleanField(default=False)
    correction_policy = models.CharField(
        max_length=15, choices=CorrectionPolicy.choices, default=CorrectionPolicy.AFTER_SUBMIT
    )
    order = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["order", "id"]

    def __str__(self):
        return self.title


class Question(models.Model):
    assessment = models.ForeignKey(Assessment, on_delete=models.CASCADE, related_name="questions")
    kind = models.CharField(max_length=10, choices=QuestionKind.choices, default=QuestionKind.SINGLE)
    prompt = models.TextField()
    points = models.PositiveSmallIntegerField(default=1)
    order = models.PositiveIntegerField(default=0)
    explanation = models.TextField(blank=True)
    accepted_answers = models.JSONField(default=list, blank=True)

    class Meta:
        ordering = ["order", "id"]


class Choice(models.Model):
    question = models.ForeignKey(Question, on_delete=models.CASCADE, related_name="choices")
    text = models.CharField(max_length=500)
    is_correct = models.BooleanField(default=False)
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["order", "id"]


class Attempt(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="attempts")
    assessment = models.ForeignKey(Assessment, on_delete=models.CASCADE, related_name="attempts")
    number = models.PositiveSmallIntegerField(default=1)
    status = models.CharField(max_length=12, choices=AttemptStatus.choices, default=AttemptStatus.IN_PROGRESS, db_index=True)
    started_at = models.DateTimeField(auto_now_add=True)
    deadline = models.DateTimeField(null=True, blank=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    total_points = models.DecimalField(max_digits=8, decimal_places=2, default=0)
    score = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    score_percent = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    passed = models.BooleanField(null=True, blank=True)
    graded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    graded_at = models.DateTimeField(null=True, blank=True)
    feedback = models.TextField(blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["assessment", "user", "number"], name="uniq_attempt_number")]
        ordering = ["-started_at", "-id"]


def answer_upload_path(instance, filename):
    ext = os.path.splitext(filename)[1].lower()
    return f"answers/{instance.attempt_id}/{uuid.uuid4().hex}{ext}"


class Answer(models.Model):
    attempt = models.ForeignKey(Attempt, on_delete=models.CASCADE, related_name="answers")
    question = models.ForeignKey(Question, on_delete=models.CASCADE, related_name="answers")
    selected_choices = models.ManyToManyField(Choice, blank=True, related_name="+")
    text = models.TextField(blank=True)
    file = models.FileField(upload_to=answer_upload_path, storage=get_private_storage, max_length=255, blank=True)
    original_name = models.CharField(max_length=255, blank=True)
    points = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True)
    is_correct = models.BooleanField(null=True, blank=True)
    feedback = models.TextField(blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["attempt", "question"], name="uniq_answer_per_question")]


@receiver(post_delete, sender=Answer)
def delete_answer_file(sender, instance, **kwargs):
    if instance.file:
        instance.file.delete(save=False)


# ------------------------------------------------------------------ Gamification
class XPEvent(models.Model):
    """Journal des XP : la contrainte d'unicité garantit qu'une action ne rapporte des XP qu'une seule fois."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="xp_events")
    amount = models.IntegerField()
    reason = models.CharField(max_length=20)
    ref_type = models.CharField(max_length=30, blank=True)
    ref_id = models.PositiveBigIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "reason", "ref_type", "ref_id"], name="uniq_xp_event")]


class UserStats(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="stats")
    total_xp = models.PositiveIntegerField(default=0)
    level = models.PositiveSmallIntegerField(default=1)


class Badge(models.Model):
    code = models.CharField(max_length=40, unique=True)
    name = models.CharField(max_length=120)
    description = models.CharField(max_length=255, blank=True)
    icon = models.CharField(max_length=50, blank=True)
    xp_reward = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return self.name


class UserBadge(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="badges")
    badge = models.ForeignKey(Badge, on_delete=models.CASCADE, related_name="awards")
    awarded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "badge"], name="uniq_user_badge")]


class Challenge(models.Model):
    title = models.CharField(max_length=160)
    description = models.TextField(blank=True)
    metric = models.CharField(max_length=20, choices=ChallengeMetric.choices)
    target = models.PositiveIntegerField()
    reward_xp = models.PositiveIntegerField(default=0)
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["-starts_at", "-id"]


# ------------------------------------------------------------------ Notifications
class Notification(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications")
    kind = models.CharField(max_length=15, choices=NotificationKind.choices)
    title = models.CharField(max_length=200)
    message = models.TextField(blank=True)
    link = models.CharField(max_length=255, blank=True)
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at", "-id"]


class NotificationSettings(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notification_settings")
    notify_grades = models.BooleanField(default=True)
    notify_achievements = models.BooleanField(default=True)
    notify_courses = models.BooleanField(default=True)
    notify_community = models.BooleanField(default=True)
