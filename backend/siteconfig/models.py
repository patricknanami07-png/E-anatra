from django.conf import settings
from django.core.validators import FileExtensionValidator
from django.db import models
from django.utils import timezone

from courses.models import Course

DEFAULT_SLOGAN = "Apprenez, pratiquez, développez vos compétences et construisez votre avenir professionnel."


def default_languages():
    return ["fr"]


class SiteSettings(models.Model):
    """Paramètres généraux de l'académie (une seule ligne, modifiable par l'administration)."""

    academy_name = models.CharField(max_length=150, default="Académie")
    slogan = models.CharField(max_length=255, default=DEFAULT_SLOGAN, blank=True)
    logo = models.ImageField(
        upload_to="site/", blank=True, validators=[FileExtensionValidator(["jpg", "jpeg", "png", "webp"])]
    )
    primary_color = models.CharField(max_length=7, default="#1d4ed8")
    secondary_color = models.CharField(max_length=7, default="#0f172a")
    contact_email = models.EmailField(blank=True)
    contact_phone = models.CharField(max_length=40, blank=True)
    address = models.TextField(blank=True)
    social_links = models.JSONField(default=dict, blank=True)
    enabled_languages = models.JSONField(default=default_languages)
    default_language = models.CharField(max_length=5, default="fr")
    terms_of_service = models.TextField(blank=True)
    privacy_policy = models.TextField(blank=True)
    community_rules = models.TextField(blank=True)
    legal_updated_at = models.DateTimeField(null=True, blank=True)
    notify_admins_payments = models.BooleanField(default=True)
    notify_admins_course_reviews = models.BooleanField(default=True)
    login_max_attempts = models.PositiveSmallIntegerField(default=5)
    login_lock_minutes = models.PositiveSmallIntegerField(default=15)
    registrations_open = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    @classmethod
    def load(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

    def __str__(self):
        return self.academy_name


class FaqItem(models.Model):
    question = models.CharField(max_length=300)
    answer = models.TextField()
    order = models.PositiveSmallIntegerField(default=0)
    is_published = models.BooleanField(default=True)

    class Meta:
        ordering = ["order", "id"]


class Testimonial(models.Model):
    """Témoignages réels uniquement : rien n'est affiché tant que l'admin ne les a pas publiés."""

    author_name = models.CharField(max_length=120)
    author_role = models.CharField(max_length=120, blank=True)
    text = models.TextField()
    course = models.ForeignKey(Course, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    is_published = models.BooleanField(default=False)
    order = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["order", "-created_at", "id"]


class ContactMessage(models.Model):
    name = models.CharField(max_length=120)
    email = models.EmailField()
    subject = models.CharField(max_length=200)
    message = models.TextField()
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    is_handled = models.BooleanField(default=False)
    handled_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    handled_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def mark_handled(self, user):
        self.is_handled, self.handled_by, self.handled_at = True, user, timezone.now()
