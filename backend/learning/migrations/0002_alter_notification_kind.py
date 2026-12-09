from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("learning", "0001_initial")]

    operations = [
        migrations.AlterField(
            model_name="notification",
            name="kind",
            field=models.CharField(
                choices=[("GRADE", "Résultats"), ("ACHIEVEMENT", "Récompenses"), ("COURSE", "Formations"), ("ADMIN", "Administration"), ("PAYMENT", "Paiements")],
                max_length=15,
            ),
        ),
    ]
