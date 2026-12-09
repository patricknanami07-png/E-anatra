import django.core.validators
import django.db.models.deletion
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models

import siteconfig.models


class Migration(migrations.Migration):
    initial = True

    dependencies = [
        ("courses", "0001_initial"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(name="SiteSettings", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("academy_name", models.CharField(default="Académie", max_length=150)),
            ("slogan", models.CharField(blank=True, default=siteconfig.models.DEFAULT_SLOGAN, max_length=255)),
            ("logo", models.ImageField(blank=True, upload_to="site/", validators=[django.core.validators.FileExtensionValidator(["jpg", "jpeg", "png", "webp"])])),
            ("primary_color", models.CharField(default="#1d4ed8", max_length=7)),
            ("secondary_color", models.CharField(default="#0f172a", max_length=7)),
            ("contact_email", models.EmailField(blank=True, max_length=254)),
            ("contact_phone", models.CharField(blank=True, max_length=40)),
            ("address", models.TextField(blank=True)),
            ("social_links", models.JSONField(blank=True, default=dict)),
            ("enabled_languages", models.JSONField(default=siteconfig.models.default_languages)),
            ("default_language", models.CharField(default="fr", max_length=5)),
            ("terms_of_service", models.TextField(blank=True)),
            ("privacy_policy", models.TextField(blank=True)),
            ("community_rules", models.TextField(blank=True)),
            ("legal_updated_at", models.DateTimeField(blank=True, null=True)),
            ("notify_admins_payments", models.BooleanField(default=True)),
            ("notify_admins_course_reviews", models.BooleanField(default=True)),
            ("login_max_attempts", models.PositiveSmallIntegerField(default=5)),
            ("login_lock_minutes", models.PositiveSmallIntegerField(default=15)),
            ("registrations_open", models.BooleanField(default=True)),
            ("updated_at", models.DateTimeField(auto_now=True)),
        ]),
        migrations.CreateModel(name="FaqItem", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("question", models.CharField(max_length=300)),
            ("answer", models.TextField()),
            ("order", models.PositiveSmallIntegerField(default=0)),
            ("is_published", models.BooleanField(default=True)),
        ], options={"ordering": ["order", "id"]}),
        migrations.CreateModel(name="Testimonial", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("author_name", models.CharField(max_length=120)),
            ("author_role", models.CharField(blank=True, max_length=120)),
            ("text", models.TextField()),
            ("is_published", models.BooleanField(default=False)),
            ("order", models.PositiveSmallIntegerField(default=0)),
            ("created_at", models.DateTimeField(auto_now_add=True)),
            ("course", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="+", to="courses.course")),
        ], options={"ordering": ["order", "-created_at", "id"]}),
        migrations.CreateModel(name="ContactMessage", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("name", models.CharField(max_length=120)),
            ("email", models.EmailField(max_length=254)),
            ("subject", models.CharField(max_length=200)),
            ("message", models.TextField()),
            ("ip_address", models.GenericIPAddressField(blank=True, null=True)),
            ("is_handled", models.BooleanField(default=False)),
            ("handled_at", models.DateTimeField(blank=True, null=True)),
            ("created_at", models.DateTimeField(auto_now_add=True)),
            ("handled_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="+", to=settings.AUTH_USER_MODEL)),
        ], options={"ordering": ["-created_at", "-id"]}),
    ]
