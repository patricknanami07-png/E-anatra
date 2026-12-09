from datetime import timedelta

from django.db.models import Q
from django.utils import timezone
from rest_framework.exceptions import APIException, ValidationError

from accounts.models import Role
from accounts.services import revoke_all_tokens
from audit.services import log_action
from learning.services import notify

from .models import Sanction, SanctionLevel, SanctionScope


class Conflict(APIException):
    status_code = 409
    default_code = "conflict"


def active_sanctions(user):
    return (
        Sanction.objects.filter(user=user, lifted_at__isnull=True)
        .exclude(level=SanctionLevel.WARNING)
        .filter(Q(ends_at__isnull=True) | Q(ends_at__gt=timezone.now()))
    )


def active_restriction(user, scope):
    """Sanction en cours qui bloque ce périmètre (le blocage « compte entier » couvre tout le reste)."""
    if not user or not user.is_authenticated or user.role != Role.ETUDIANT:
        return None
    return active_sanctions(user).filter(Q(scope=scope) | Q(scope=SanctionScope.ACCOUNT)).order_by("-created_at").first()


def restriction_payload(sanction):
    until = sanction.ends_at
    if sanction.scope == SanctionScope.ACCOUNT:
        message = "Votre compte est suspendu"
    elif sanction.scope == SanctionScope.COMMUNITY:
        message = "Votre accès à la communauté est suspendu"
    else:
        message = "Votre accès aux formations est suspendu"
    message += f" jusqu'au {timezone.localtime(until):%d/%m/%Y à %H:%M}." if until else " de façon définitive."
    return {
        "code": {"ACCOUNT": "account_suspended", "COMMUNITY": "community_blocked", "COURSES": "courses_blocked"}[sanction.scope],
        "detail": message, "scope": sanction.scope, "level": sanction.level,
        "reason": sanction.get_reason_display(), "until": until, "permanent": until is None,
    }


def issue_sanction(admin, user, level, scope, reason, details="", duration_days=None, confirm=False, request=None):
    if user.role != Role.ETUDIANT:
        raise ValidationError({"user": "Seuls les comptes étudiants peuvent être sanctionnés."})
    ends_at = None
    if level == SanctionLevel.WARNING:
        scope = ""
    else:
        if not scope:
            raise ValidationError({"scope": "Précisez le périmètre : compte, communauté ou formations."})
        if level == SanctionLevel.TEMPORARY:
            if not duration_days:
                raise ValidationError({"duration_days": "La durée (en jours) est obligatoire pour une suspension temporaire."})
            ends_at = timezone.now() + timedelta(days=duration_days)
        else:
            if not confirm:
                raise ValidationError({"confirm": "Une suspension définitive exige une confirmation explicite (confirm: true)."})
            if active_sanctions(user).filter(level=SanctionLevel.PERMANENT, scope=scope).exists():
                raise Conflict({"code": "already_active", "detail": "Une suspension définitive est déjà en cours pour ce périmètre."})
    sanction = Sanction.objects.create(
        user=user, level=level, scope=scope, reason=reason, details=details, ends_at=ends_at, issued_by=admin
    )
    if scope == SanctionScope.ACCOUNT:
        revoke_all_tokens(user)
    label = sanction.get_level_display()
    notify(
        user, "ADMIN", label,
        f"Motif : {sanction.get_reason_display()}." + (f" {restriction_payload(sanction)['detail']}" if scope else ""),
        "/profil/sanctions",
    )
    log_action(
        "sanction.issued", request, actor=admin, target=sanction,
        metadata={"user_id": user.pk, "level": level, "scope": scope, "reason": reason, "days": duration_days},
    )
    return sanction


def lift_sanction(admin, sanction, reason, request=None):
    if sanction.level == SanctionLevel.WARNING:
        raise ValidationError({"detail": "Un avertissement ne se lève pas : il reste dans l'historique."})
    if sanction.lifted_at is not None:
        raise ValidationError({"detail": "Cette sanction a déjà été levée."})
    sanction.lifted_at, sanction.lifted_by, sanction.lift_reason = timezone.now(), admin, reason
    sanction.save(update_fields=["lifted_at", "lifted_by", "lift_reason"])
    notify(sanction.user, "ADMIN", "Sanction levée", "Votre accès a été rétabli.", "/profil/sanctions")
    log_action("sanction.lifted", request, actor=admin, target=sanction, metadata={"user_id": sanction.user_id, "reason": reason})
    return sanction
