from django.conf import settings
from django.contrib.auth.tokens import default_token_generator
from django.core.mail import send_mail
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken

from .models import Role, User

ROLES_MANAGEABLE_BY_ADMIN = (Role.FORMATEUR, Role.ETUDIANT)


def can_assign_role(actor, role):
    if actor.role == Role.SUPER_ADMIN:
        return True
    if actor.role == Role.ADMIN:
        return role in ROLES_MANAGEABLE_BY_ADMIN
    return False


def can_manage_user(actor, target):
    if actor.role == Role.SUPER_ADMIN:
        return True
    if actor.role == Role.ADMIN:
        return target.role in ROLES_MANAGEABLE_BY_ADMIN
    return False


def active_super_admin_count():
    return User.objects.filter(role=Role.SUPER_ADMIN, is_active=True).count()


def revoke_all_tokens(user):
    """Invalide toutes les sessions (refresh tokens) d'un utilisateur."""
    for token in OutstandingToken.objects.filter(user=user):
        BlacklistedToken.objects.get_or_create(token=token)


def send_password_reset_email(user):
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)
    link = f"{settings.FRONTEND_URL.rstrip('/')}/reinitialiser-mot-de-passe?uid={uid}&token={token}"
    send_mail(
        subject=f"{settings.ACADEMY_NAME} – Réinitialisation de votre mot de passe",
        message=(
            f"Bonjour {user.first_name},\n\n"
            "Vous avez demandé la réinitialisation de votre mot de passe. "
            "Ouvrez le lien ci-dessous (valable 1 heure) :\n\n"
            f"{link}\n\n"
            "Si vous n'êtes pas à l'origine de cette demande, ignorez ce message."
        ),
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[user.email],
    )
