import django.core.validators
import django.db.models.deletion
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models

import courses.storage
import payments.models


class Migration(migrations.Migration):
    initial = True

    dependencies = [
        ("courses", "0001_initial"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(name="PaymentMethod", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("name", models.CharField(max_length=120)),
            ("kind", models.CharField(choices=[("MOBILE_MONEY", "Mobile Money"), ("BANK_TRANSFER", "Virement bancaire"), ("CARD", "Carte bancaire"), ("WALLET", "Portefeuille électronique"), ("OTHER", "Autre")], default="MOBILE_MONEY", max_length=20)),
            ("provider", models.CharField(default="manual", max_length=30)),
            ("beneficiary_name", models.CharField(blank=True, max_length=150)),
            ("account_number", models.CharField(blank=True, max_length=120)),
            ("instructions", models.TextField(blank=True)),
            ("extra_info", models.TextField(blank=True)),
            ("image", models.ImageField(blank=True, upload_to="payment_methods/", validators=[django.core.validators.FileExtensionValidator(["jpg", "jpeg", "png", "webp"])])),
            ("internal_note", models.TextField(blank=True)),
            ("is_active", models.BooleanField(default=True)),
            ("order", models.PositiveSmallIntegerField(default=0)),
            ("created_at", models.DateTimeField(auto_now_add=True)),
        ], options={"ordering": ["order", "id"]}),
        migrations.CreateModel(name="Plan", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("name", models.CharField(max_length=120)),
            ("description", models.TextField(blank=True)),
            ("price", models.DecimalField(decimal_places=2, max_digits=10)),
            ("currency", models.CharField(default="MGA", max_length=3)),
            ("duration_days", models.PositiveIntegerField()),
            ("is_active", models.BooleanField(default=True)),
            ("order", models.PositiveSmallIntegerField(default=0)),
            ("created_at", models.DateTimeField(auto_now_add=True)),
            ("schools", models.ManyToManyField(blank=True, related_name="plans", to="courses.school")),
        ], options={"ordering": ["order", "id"]}),
        migrations.CreateModel(name="Subscription", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("status", models.CharField(choices=[("ACTIVE", "Actif"), ("SUSPENDED", "Suspendu"), ("CANCELED", "Résilié"), ("EXPIRED", "Expiré")], db_index=True, default="ACTIVE", max_length=10)),
            ("started_at", models.DateTimeField(default=django.utils.timezone.now)),
            ("ends_at", models.DateTimeField()),
            ("suspended_at", models.DateTimeField(blank=True, null=True)),
            ("reminder_sent_at", models.DateTimeField(blank=True, null=True)),
            ("reason", models.CharField(blank=True, max_length=255)),
            ("created_at", models.DateTimeField(auto_now_add=True)),
            ("granted_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="+", to=settings.AUTH_USER_MODEL)),
            ("plan", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="subscriptions", to="payments.plan")),
            ("user", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="subscriptions", to=settings.AUTH_USER_MODEL)),
        ], options={"ordering": ["-created_at", "-id"]}),
        migrations.CreateModel(name="Transaction", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("amount", models.DecimalField(decimal_places=2, max_digits=10)),
            ("currency", models.CharField(max_length=3)),
            ("method_name", models.CharField(max_length=120)),
            ("reference", models.CharField(blank=True, db_index=True, max_length=120)),
            ("payer_name", models.CharField(blank=True, max_length=150)),
            ("payer_phone", models.CharField(blank=True, max_length=40)),
            ("note", models.TextField(blank=True)),
            ("proof", models.FileField(blank=True, max_length=255, storage=courses.storage.get_private_storage, upload_to=payments.models.proof_upload_path)),
            ("proof_original_name", models.CharField(blank=True, max_length=255)),
            ("status", models.CharField(choices=[("PENDING", "En attente de vérification"), ("CONFIRMED", "Confirmé"), ("REFUSED", "Refusé"), ("REFUNDED", "Remboursé"), ("CANCELED", "Annulé")], db_index=True, default="PENDING", max_length=10)),
            ("refusal_reason", models.TextField(blank=True)),
            ("received_amount", models.DecimalField(blank=True, decimal_places=2, max_digits=10, null=True)),
            ("reviewed_at", models.DateTimeField(blank=True, null=True)),
            ("refund_reason", models.TextField(blank=True)),
            ("refunded_at", models.DateTimeField(blank=True, null=True)),
            ("days_granted", models.PositiveIntegerField(default=0)),
            ("is_renewal", models.BooleanField(default=False)),
            ("created_at", models.DateTimeField(auto_now_add=True, db_index=True)),
            ("updated_at", models.DateTimeField(auto_now=True)),
            ("course", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="transactions", to="courses.course")),
            ("course_grant", models.OneToOneField(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="+", to="courses.courseaccessgrant")),
            ("method", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="transactions", to="payments.paymentmethod")),
            ("plan", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="transactions", to="payments.plan")),
            ("refunded_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="+", to=settings.AUTH_USER_MODEL)),
            ("reviewed_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="+", to=settings.AUTH_USER_MODEL)),
            ("subscription", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="transactions", to="payments.subscription")),
            ("user", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="transactions", to=settings.AUTH_USER_MODEL)),
        ], options={"ordering": ["-created_at", "-id"]}),
        migrations.CreateModel(name="TransactionEvent", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("action", models.CharField(max_length=20)),
            ("note", models.TextField(blank=True)),
            ("created_at", models.DateTimeField(auto_now_add=True)),
            ("actor", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="+", to=settings.AUTH_USER_MODEL)),
            ("transaction", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="events", to="payments.transaction")),
        ], options={"ordering": ["created_at", "id"]}),
        migrations.AddConstraint(model_name="transaction", constraint=models.CheckConstraint(
            condition=models.Q(models.Q(("course__isnull", False), ("plan__isnull", True)), models.Q(("course__isnull", True), ("plan__isnull", False)), _connector="OR"),
            name="transaction_course_xor_plan")),
        migrations.AddConstraint(model_name="transaction", constraint=models.UniqueConstraint(
            condition=models.Q(("status", "PENDING"), ("course__isnull", False)), fields=("user", "course"),
            name="uniq_pending_course_transaction")),
        migrations.AddConstraint(model_name="transaction", constraint=models.UniqueConstraint(
            condition=models.Q(("status", "PENDING"), ("plan__isnull", False)), fields=("user", "plan"),
            name="uniq_pending_plan_transaction")),
    ]
