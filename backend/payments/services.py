import os
from datetime import timedelta
from decimal import Decimal

from django.db import IntegrityError, transaction as db_transaction
from django.db.models import Count, Q, Sum
from django.utils import timezone
from rest_framework.exceptions import APIException, ValidationError

from accounts.models import ADMIN_ROLES, User
from audit.services import log_action
from courses.models import CourseAccessGrant, CourseStatus, Enrollment
from courses.services import has_active_grant
from learning.services import notify

from .models import (
    Subscription, SubscriptionStatus, Transaction, TransactionEvent, TransactionStatus,
)


class Conflict(APIException):
    status_code = 409
    default_detail = "Conflit."
    default_code = "conflict"


def conflict(code, detail):
    return Conflict({"code": code, "detail": detail})


# ============================================================ Accès via abonnement
def has_subscription_access(user, course):
    """Vrai si l'utilisateur a un abonnement actif couvrant l'école de cette formation."""
    if not user or not user.is_authenticated:
        return False
    school_id = course.category.school_id
    return (
        Subscription.objects.filter(user=user, status=SubscriptionStatus.ACTIVE, ends_at__gt=timezone.now())
        .filter(Q(plan__schools__isnull=True) | Q(plan__schools=school_id))
        .exists()
    )


# ============================================================ Historique
def add_event(tx, action, actor=None, note=""):
    return TransactionEvent.objects.create(transaction=tx, action=action, actor=actor, note=note)


def notify_admins(title, message, link):
    from siteconfig.services import site

    if not site().notify_admins_payments:
        return
    for admin in User.objects.filter(role__in=ADMIN_ROLES, is_active=True):
        notify(admin, "ADMIN", title, message, link)


# ============================================================ Création d'un paiement (étudiant)
def create_transaction(user, data):
    """Crée une demande de paiement. Le montant vient TOUJOURS du serveur (prix de la formation / de l'offre)."""
    course, plan, method = data.get("course"), data.get("plan"), data["method"]
    if course is not None:
        if course.status != CourseStatus.PUBLISHED or not course.is_premium or course.price <= 0:
            raise ValidationError({"course": "Cette formation n'est pas disponible à l'achat."})
        if has_active_grant(user, course):
            raise conflict("already_has_access", "Vous avez déjà accès à cette formation.")
        amount, currency = course.price, course.currency
        duplicate_pending = Transaction.objects.filter(user=user, course=course, status=TransactionStatus.PENDING)
    else:
        if not plan.is_active:
            raise ValidationError({"plan": "Cette offre n'est plus disponible."})
        if Subscription.objects.filter(user=user, plan=plan, status=SubscriptionStatus.SUSPENDED).exists():
            raise conflict("subscription_suspended", "Votre abonnement est suspendu : contactez l'administration.")
        amount, currency = plan.price, plan.currency
        duplicate_pending = Transaction.objects.filter(user=user, plan=plan, status=TransactionStatus.PENDING)
    if duplicate_pending.exists():
        raise conflict("pending_exists", "Un paiement est déjà en attente de vérification pour cet achat.")

    reference = (data.get("reference") or "").strip()
    if reference and Transaction.objects.filter(
        method=method, reference__iexact=reference,
        status__in=[TransactionStatus.PENDING, TransactionStatus.CONFIRMED],
    ).exists():
        raise conflict("duplicate_reference", "Cette référence de paiement a déjà été utilisée.")

    proof = data.get("proof")
    try:
        with db_transaction.atomic():
            tx = Transaction.objects.create(
                user=user, course=course, plan=plan, amount=amount, currency=currency, method=method,
                method_name=method.name, reference=reference, payer_name=data.get("payer_name", ""),
                payer_phone=data.get("payer_phone", ""), note=data.get("note", ""),
                proof=proof if proof else "", proof_original_name=os.path.basename(proof.name)[:255] if proof else "",
            )
            add_event(tx, "CREATED", user)
    except IntegrityError:
        raise conflict("pending_exists", "Un paiement est déjà en attente de vérification pour cet achat.")
    notify_admins("Paiement à vérifier", f"{user.full_name} — {tx.target_label} ({tx.amount} {tx.currency})", f"/admin/transactions/{tx.pk}")
    return tx


def cancel_transaction(tx, user):
    if tx.status != TransactionStatus.PENDING:
        raise ValidationError({"detail": "Seul un paiement en attente peut être annulé."})
    tx.status = TransactionStatus.CANCELED
    tx.save(update_fields=["status", "updated_at"])
    add_event(tx, "CANCELED", user)
    return tx


# ============================================================ Abonnements
def grant_subscription(user, plan, days, actor=None, reason=""):
    """Crée un abonnement, ou prolonge l'abonnement actif de la même offre (renouvellement)."""
    now = timezone.now()
    sub = Subscription.objects.filter(user=user, plan=plan, status=SubscriptionStatus.ACTIVE, ends_at__gt=now).order_by("-ends_at").first()
    renewed = sub is not None
    if renewed:
        sub.ends_at += timedelta(days=days)
        sub.reminder_sent_at = None
        sub.save(update_fields=["ends_at", "reminder_sent_at"])
    else:
        sub = Subscription.objects.create(
            user=user, plan=plan, status=SubscriptionStatus.ACTIVE, started_at=now,
            ends_at=now + timedelta(days=days), granted_by=actor, reason=reason,
        )
    return sub, renewed


def expire_subscriptions():
    """À planifier (cron) : marque les abonnements échus et envoie les rappels (3 jours avant)."""
    now = timezone.now()
    expired = list(Subscription.objects.filter(status=SubscriptionStatus.ACTIVE, ends_at__lte=now).select_related("plan", "user"))
    for sub in expired:
        sub.status = SubscriptionStatus.EXPIRED
        sub.save(update_fields=["status"])
        notify(sub.user, "PAYMENT", "Abonnement expiré", f"Votre abonnement « {sub.plan.name} » a expiré. Renouvelez-le pour garder l'accès Premium.", "/tarifs")
    soon = Subscription.objects.filter(
        status=SubscriptionStatus.ACTIVE, ends_at__gt=now, ends_at__lte=now + timedelta(days=3), reminder_sent_at__isnull=True
    ).select_related("plan", "user")
    reminded = 0
    for sub in soon:
        notify(sub.user, "PAYMENT", "Votre abonnement expire bientôt", f"« {sub.plan.name} » se termine le {sub.ends_at:%d/%m/%Y}.", "/tarifs")
        sub.reminder_sent_at = now
        sub.save(update_fields=["reminder_sent_at"])
        reminded += 1
    return len(expired), reminded


# ============================================================ Décisions de l'administration
def _lock(tx):
    return (
        Transaction.objects.select_for_update(of=("self",))
        .select_related("user", "course", "plan", "method")
        .get(pk=tx.pk)
    )


def confirm_transaction(tx, actor=None, received_amount=None, source="admin", request=None):
    """Active l'accès UNIQUEMENT ici. Appelée par la validation manuelle ou par un webhook vérifié."""
    with db_transaction.atomic():
        tx = _lock(tx)
        if tx.status != TransactionStatus.PENDING:
            raise ValidationError({"detail": "Ce paiement n'est plus en attente."})
        if not tx.reference and not tx.proof:
            raise ValidationError({"detail": "Aucune référence ni preuve de paiement : confirmation impossible."})
        if received_amount is not None:
            received_amount = Decimal(received_amount)
            if received_amount < tx.amount:
                raise ValidationError({"received_amount": f"Montant reçu insuffisant (attendu : {tx.amount} {tx.currency})."})
            tx.received_amount = received_amount
        now = timezone.now()
        tx.status, tx.reviewed_by, tx.reviewed_at = TransactionStatus.CONFIRMED, actor, now
        if tx.course_id:
            grant = CourseAccessGrant.objects.create(
                user=tx.user, course=tx.course, granted_by=actor, reason=f"Paiement #{tx.pk}"
            )
            Enrollment.objects.get_or_create(user=tx.user, course=tx.course)
            tx.course_grant = grant
            message = f"Votre accès à « {tx.course.title} » est activé."
        else:
            sub, renewed = grant_subscription(tx.user, tx.plan, tx.plan.duration_days, actor, f"Paiement #{tx.pk}")
            tx.subscription, tx.days_granted, tx.is_renewal = sub, tx.plan.duration_days, renewed
            message = f"Votre abonnement « {tx.plan.name} » est actif jusqu'au {sub.ends_at:%d/%m/%Y}."
        tx.save()
        add_event(tx, "CONFIRMED", actor, source)
    notify(tx.user, "PAYMENT", "Paiement confirmé", message, "/profil/paiements")
    log_action("payment.confirmed", request, actor=actor, target=tx, metadata={"source": source, "amount": str(tx.amount)})
    return tx


def refuse_transaction(tx, actor, reason):
    with db_transaction.atomic():
        tx = _lock(tx)
        if tx.status != TransactionStatus.PENDING:
            raise ValidationError({"detail": "Ce paiement n'est plus en attente."})
        tx.status, tx.refusal_reason = TransactionStatus.REFUSED, reason
        tx.reviewed_by, tx.reviewed_at = actor, timezone.now()
        tx.save()
        add_event(tx, "REFUSED", actor, reason)
    notify(tx.user, "PAYMENT", "Paiement refusé", f"Motif : {reason}", "/profil/paiements")
    return tx


def refund_transaction(tx, actor, reason):
    """Rembourse : l'accès obtenu grâce à ce paiement est retiré."""
    with db_transaction.atomic():
        tx = _lock(tx)
        if tx.status != TransactionStatus.CONFIRMED:
            raise ValidationError({"detail": "Seul un paiement confirmé peut être remboursé."})
        now = timezone.now()
        if tx.course_grant_id and tx.course_grant.revoked_at is None:
            tx.course_grant.revoked_at = now
            tx.course_grant.save(update_fields=["revoked_at"])
        if tx.subscription_id:
            sub = tx.subscription
            sub.ends_at -= timedelta(days=tx.days_granted)
            if sub.ends_at <= now:
                sub.ends_at, sub.status = now, SubscriptionStatus.CANCELED
            sub.save(update_fields=["ends_at", "status"])
        tx.status, tx.refund_reason, tx.refunded_by, tx.refunded_at = TransactionStatus.REFUNDED, reason, actor, now
        tx.save()
        add_event(tx, "REFUNDED", actor, reason)
    notify(tx.user, "PAYMENT", "Paiement remboursé", f"Motif : {reason}", "/profil/paiements")
    return tx


# ============================================================ Statistiques
def summary(since=None):
    qs = Transaction.objects.all()
    if since:
        qs = qs.filter(created_at__gte=since)
    counts = {s: 0 for s in TransactionStatus.values}
    for row in qs.values("status").annotate(n=Count("id")):
        counts[row["status"]] = row["n"]
    totals = lambda status: {
        r["currency"]: r["total"] for r in qs.filter(status=status).values("currency").annotate(total=Sum("amount"))
    }
    return {
        "counts": counts,
        "confirmed_revenue": totals(TransactionStatus.CONFIRMED),
        "refunded_total": totals(TransactionStatus.REFUNDED),
        "pending_to_review": counts[TransactionStatus.PENDING],
        "active_subscriptions": Subscription.objects.filter(status=SubscriptionStatus.ACTIVE, ends_at__gt=timezone.now()).count(),
    }
