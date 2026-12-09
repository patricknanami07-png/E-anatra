from django.contrib import admin

from .models import Assessment, Badge, Challenge, Choice, Question


@admin.register(Badge)
class BadgeAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "xp_reward", "is_active")


@admin.register(Challenge)
class ChallengeAdmin(admin.ModelAdmin):
    list_display = ("title", "metric", "target", "reward_xp", "starts_at", "ends_at", "is_active")


class QuestionInline(admin.StackedInline):
    model = Question
    extra = 0
    fields = ("kind", "prompt", "points", "order", "explanation", "accepted_answers")
    show_change_link = True


@admin.register(Assessment)
class AssessmentAdmin(admin.ModelAdmin):
    """Quiz, exercices et examens. Ajoutez les questions ci-dessous, puis cochez « Publié »."""

    list_display = ("title", "course", "kind", "is_published", "is_required", "time_limit_minutes", "pass_score")
    list_filter = ("kind", "is_published", "course")
    search_fields = ("title",)
    inlines = [QuestionInline]


class ChoiceInline(admin.TabularInline):
    model = Choice
    extra = 2
    fields = ("text", "is_correct", "order")


@admin.register(Question)
class QuestionAdmin(admin.ModelAdmin):
    list_display = ("prompt", "assessment", "kind", "points")
    list_filter = ("kind", "assessment")
    inlines = [ChoiceInline]
