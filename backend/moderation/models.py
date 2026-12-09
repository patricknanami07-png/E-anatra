from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone


class SanctionLevel(models.TextChoices):
    WARNING = "WARNING", "Avertissement"
    TEMPORARY = "TEMPORARY", "Suspension temporaire"
    PERMANENT = "PERMANENT", "Suspension définitive"


class SanctionScope(models.TextChoices):
    ACCOUNT = "ACCOUNT", "Compte entier"
    COMMUNITY = "COMMUNITY", "Communauté uniquement"
    COURSES = "COURSES", "Accès aux formations"


class SanctionReason(models.TextChoices):
    INSULTS = "INSULTS", "Insultes"
    HARASSMENT = "HARASSMENT", "Harcèlement"
    SPAM = "SPAM", "Spam"
    FRAUD = "FRAUD", "Fraude"
    IMPERSONATION = "IMPERSONATION", "Usurpation d'identité"
    FORBIDDEN_CONTENT = "FORBIDDEN_CONTENT", "Publication de contenu interdit"
    DISRUPTION = "DISRUPTION", "Perturbation de la communauté"
    RULES_VIOLATION = "RULES_VIOLATION", "Violation du règlement intérieur"


class Sanction(models.Model):
    """Avertissement ou suspension. Jamais supprimée : on la lève, l'historique reste."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="sanctions")
    level = models.CharField(max_length=10, choices=SanctionLevel.choices)
    scope = models.CharField(max_length=10, choices=SanctionScope.choices, blank=True)
    reason = models.CharField(max_length=20, choices=SanctionReason.choices)
    details = models.TextField(blank=True)
    starts_at = models.DateTimeField(default=timezone.now)
    ends_at = models.DateTimeField(null=True, blank=True)
    issued_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    lifted_at = models.DateTimeField(null=True, blank=True)
    lifted_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    lift_reason = models.TextField(blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.CheckConstraint(
                condition=Q(level="WARNING", scope="") | (~Q(level="WARNING") & ~Q(scope="")),
                name="sanction_scope_matches_level",
            ),
        ]

    @property
    def is_active(self):
        if self.level == SanctionLevel.WARNING or self.lifted_at is not None:
            return False
        return self.ends_at is None or self.ends_at > timezone.now()
