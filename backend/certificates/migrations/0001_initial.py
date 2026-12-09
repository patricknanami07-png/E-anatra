import django.core.validators
import django.db.models.deletion
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models

import certificates.models


class Migration(migrations.Migration):
    initial = True

    dependencies = [
        ("courses", "0001_initial"),
        ("learning", "0001_initial"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(name="CertificateTemplate", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("name", models.CharField(max_length=120)),
            ("title", models.CharField(default="Certificat de réussite", max_length=150)),
            ("subtitle", models.CharField(default="Ce certificat est décerné à", max_length=255)),
            ("signer_name", models.CharField(blank=True, max_length=120)),
            ("signer_title", models.CharField(blank=True, max_length=120)),
            ("footer_text", models.TextField(blank=True)),
            ("primary_color", models.CharField(default="#1d4ed8", max_length=7)),
            ("is_default", models.BooleanField(default=False)),
            ("created_at", models.DateTimeField(auto_now_add=True)),
        ], options={"ordering": ["-is_default", "id"]}),
        migrations.CreateModel(name="CertificateCriteria", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("is_enabled", models.BooleanField(default=True)),
            ("min_average_percent", models.PositiveSmallIntegerField(default=0)),
            ("updated_at", models.DateTimeField(auto_now=True)),
            ("course", models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name="certificate_criteria", to="courses.course")),
            ("final_exam", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="+", to="learning.assessment")),
            ("required_modules", models.ManyToManyField(blank=True, related_name="+", to="courses.module")),
            ("template", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="+", to="certificates.certificatetemplate")),
        ]),
        migrations.CreateModel(name="Certificate", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("identifier", models.CharField(default=certificates.models.generate_identifier, max_length=20, unique=True)),
            ("issued_at", models.DateTimeField(default=django.utils.timezone.now)),
            ("student_name", models.CharField(max_length=300)),
            ("course_title", models.CharField(max_length=200)),
            ("academy_name", models.CharField(max_length=150)),
            ("score_percent", models.DecimalField(blank=True, decimal_places=2, max_digits=5, null=True)),
            ("template_data", models.JSONField(blank=True, default=dict)),
            ("status", models.CharField(choices=[("VALID", "Valide"), ("REVOKED", "Révoqué")], db_index=True, default="VALID", max_length=10)),
            ("revoked_at", models.DateTimeField(blank=True, null=True)),
            ("revoke_reason", models.TextField(blank=True)),
            ("course", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="certificates", to="courses.course")),
            ("revoked_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="+", to=settings.AUTH_USER_MODEL)),
            ("user", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="certificates", to=settings.AUTH_USER_MODEL)),
        ], options={"ordering": ["-issued_at", "-id"]}),
        migrations.AddConstraint(model_name="certificate", constraint=models.UniqueConstraint(fields=("user", "course"), name="uniq_certificate_per_course")),
    ]
