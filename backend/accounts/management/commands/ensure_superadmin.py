import os

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand

from accounts.models import Role, User


class Command(BaseCommand):
    help = "Crée le Super administrateur initial depuis DJANGO_SUPERADMIN_EMAIL / _PASSWORD."

    def handle(self, *args, **options):
        email = os.environ.get("DJANGO_SUPERADMIN_EMAIL", "").strip().lower()
        password = os.environ.get("DJANGO_SUPERADMIN_PASSWORD", "")
        if not email or not password:
            self.stdout.write("Aucun Super administrateur configuré (variables vides) : ignoré.")
            return
        if User.objects.filter(role=Role.SUPER_ADMIN).exists():
            self.stdout.write("Un Super administrateur existe déjà : rien à faire.")
            return
        try:
            validate_password(password)
        except ValidationError as exc:
            self.stderr.write("Mot de passe Super admin refusé : " + " ".join(exc.messages))
            return
        User.objects.create_superuser(
            email=email,
            password=password,
            first_name=os.environ.get("DJANGO_SUPERADMIN_FIRST_NAME", "Super"),
            last_name=os.environ.get("DJANGO_SUPERADMIN_LAST_NAME", "Admin"),
        )
        self.stdout.write(self.style.SUCCESS(f"Super administrateur créé : {email}"))
