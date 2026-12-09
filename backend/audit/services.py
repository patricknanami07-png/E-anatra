import ipaddress
import logging

from django.conf import settings

from .models import AuditLog

logger = logging.getLogger(__name__)


def get_client_ip(request):
    if request is None:
        return None
    raw = request.META.get("REMOTE_ADDR")
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR")
    if settings.TRUST_PROXY_HEADERS and forwarded:
        raw = forwarded.split(",")[0].strip()
    try:
        return str(ipaddress.ip_address(raw))
    except (ValueError, TypeError):
        return None


def log_action(action, request=None, actor=None, actor_email="", target=None, metadata=None):
    """Enregistre une action sensible. Ne doit jamais faire échouer la requête."""
    try:
        if actor is None and request is not None:
            user = getattr(request, "user", None)
            if user is not None and user.is_authenticated:
                actor = user
        AuditLog.objects.create(
            actor=actor,
            actor_email=(actor.email if actor else actor_email) or "",
            action=action,
            target_type=target.__class__.__name__ if target is not None else "",
            target_id=str(target.pk) if target is not None else "",
            target_label=str(target)[:255] if target is not None else "",
            metadata=metadata or {},
            ip_address=get_client_ip(request),
        )
    except Exception:  # pragma: no cover
        logger.exception("Échec de l'écriture du journal d'audit (%s)", action)
