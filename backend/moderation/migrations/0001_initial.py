import django.core.validators
import django.db.models.deletion
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models



class Migration(migrations.Migration):
    initial = True

    dependencies = [migrations.swappable_dependency(settings.AUTH_USER_MODEL)]

    operations = [
        migrations.CreateModel(name="Sanction", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("level", models.CharField(choices=[("WARNING", "Avertissement"), ("TEMPORARY", "Suspension temporaire"), ("PERMANENT", "Suspension définitive")], max_length=10)),
            ("scope", models.CharField(blank=True, choices=[("ACCOUNT", "Compte entier"), ("COMMUNITY", "Communauté uniquement"), ("COURSES", "Accès aux formations")], max_length=10)),
            ("reason", models.CharField(choices=[("INSULTS", "Insultes"), ("HARASSMENT", "Harcèlement"), ("SPAM", "Spam"), ("FRAUD", "Fraude"), ("IMPERSONATION", "Usurpation d'identité"), ("FORBIDDEN_CONTENT", "Publication de contenu interdit"), ("DISRUPTION", "Perturbation de la communauté"), ("RULES_VIOLATION", "Violation du règlement intérieur")], max_length=20)),
            ("details", models.TextField(blank=True)),
            ("starts_at", models.DateTimeField(default=django.utils.timezone.now)),
            ("ends_at", models.DateTimeField(blank=True, null=True)),
            ("created_at", models.DateTimeField(auto_now_add=True, db_index=True)),
            ("lifted_at", models.DateTimeField(blank=True, null=True)),
            ("lift_reason", models.TextField(blank=True)),
            ("issued_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="+", to=settings.AUTH_USER_MODEL)),
            ("lifted_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="+", to=settings.AUTH_USER_MODEL)),
            ("user", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="sanctions", to=settings.AUTH_USER_MODEL)),
        ], options={"ordering": ["-created_at", "-id"]}),
        migrations.AddConstraint(model_name="sanction", constraint=models.CheckConstraint(
            condition=models.Q(models.Q(("level", "WARNING"), ("scope", "")), models.Q(models.Q(("level", "WARNING"), _negated=True), models.Q(("scope", ""), _negated=True)), _connector="OR"),
            name="sanction_scope_matches_level")),
    ]
