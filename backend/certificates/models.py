import secrets

from django.conf import settings
from django.db import models
from django.utils import timezone

from courses.models import Course, Module
from learning.models import Assessment

ID_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # sans caractères ambigus (0/O, 1/I)


def generate_identifier():
    groups = ["".join(secrets.choice(ID_ALPHABET) for _ in range(4)) for _ in range(3)]
    return "AC-" + "-".join(groups)


class CertificateStatus(models.TextChoices):
    VALID = "VALID", "Valide"
    REVOKED = "REVOKED", "Révoqué"


class CertificateTemplate(models.Model):
    name = models.CharField(max_length=120)
    title = models.CharField(max_length=150, default="Certificat de réussite")
    subtitle = models.CharField(max_length=255, default="Ce certificat est décerné à")
    signer_name = models.CharField(max_length=120, blank=True)
    signer_title = models.CharField(max_length=120, blank=True)
    footer_text = models.TextField(blank=True)
    primary_color = models.CharField(max_length=7, default="#1d4ed8")
    is_default = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-is_default", "id"]

    def __str__(self):
        return self.name


class CertificateCriteria(models.Model):
    """Conditions de délivrance du certificat d'une formation (configurées par l'administration)."""

    course = models.OneToOneField(Course, on_delete=models.CASCADE, related_name="certificate_criteria")
    is_enabled = models.BooleanField(default=True)
    required_modules = models.ManyToManyField(Module, blank=True, related_name="+")  # vide = tous les modules
    min_average_percent = models.PositiveSmallIntegerField(default=0)
    final_exam = models.ForeignKey(Assessment, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    template = models.ForeignKey(CertificateTemplate, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    updated_at = models.DateTimeField(auto_now=True)


class Certificate(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="certificates")
    course = models.ForeignKey(Course, on_delete=models.PROTECT, related_name="certificates")
    identifier = models.CharField(max_length=20, unique=True, default=generate_identifier)
    issued_at = models.DateTimeField(default=timezone.now)
    student_name = models.CharField(max_length=300)
    course_title = models.CharField(max_length=200)
    academy_name = models.CharField(max_length=150)
    score_percent = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    template_data = models.JSONField(default=dict, blank=True)
    status = models.CharField(max_length=10, choices=CertificateStatus.choices, default=CertificateStatus.VALID, db_index=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    revoked_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    revoke_reason = models.TextField(blank=True)

    class Meta:
        ordering = ["-issued_at", "-id"]
        constraints = [models.UniqueConstraint(fields=["user", "course"], name="uniq_certificate_per_course")]
