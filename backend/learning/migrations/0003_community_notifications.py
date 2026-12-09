from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("learning", "0002_alter_notification_kind")]

    operations = [
        migrations.AlterField(
            model_name="notification",
            name="kind",
            field=models.CharField(
                choices=[("GRADE", "Résultats"), ("ACHIEVEMENT", "Récompenses"), ("COURSE", "Formations"), ("ADMIN", "Administration"), ("PAYMENT", "Paiements"), ("COMMUNITY", "Communauté")],
                max_length=15,
            ),
        ),
        migrations.AddField(
            model_name="notificationsettings",
            name="notify_community",
            field=models.BooleanField(default=True),
        ),
    ]
