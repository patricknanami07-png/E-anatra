from collections import defaultdict
from datetime import timedelta

from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.utils import timezone
from rest_framework.exceptions import APIException, PermissionDenied, ValidationError

from accounts.models import ADMIN_ROLES, Role
from audit.services import log_action
from learning.models import UserStats
from learning.services import notify

from .models import (
    Comment, Group, MemberProfile, Membership, Post, Reaction, Report, ReportStatus, WhoCanPost,
)

STAFF_ROLES = (Role.FORMATEUR, *ADMIN_ROLES)
MAX_PINNED = 3
AUTO_HIDE_REPORTS = 3
DUPLICATE_WINDOW = timedelta(minutes=10)


class Conflict(APIException):
    status_code = 409
    default_code = "conflict"


def conflict(code, detail):
    return Conflict({"code": code, "detail": detail})


def is_admin(user):
    return bool(user and user.is_authenticated and user.role in ADMIN_ROLES)


def is_staff_member(user):
    return bool(user and user.is_authenticated and user.role in STAFF_ROLES)


# ============================================================ Visibilité et droits
def visible_groups(user):
    qs = Group.objects.filter(is_active=True)
    if is_admin(user):
        return qs
    if user and user.is_authenticated:
        return qs.filter(Q(visibility="PUBLIC") | Q(memberships__user=user)).distinct()
    return qs.filter(visibility="PUBLIC")


def is_member(user, group):
    return bool(user and user.is_authenticated and Membership.objects.filter(user=user, group=group).exists())


def can_post_in(user, group):
    """Retourne None si autorisé, sinon (code, message)."""
    if not user or not user.is_authenticated:
        return ("auth_required", "Connectez-vous pour participer.")
    if not group.is_active:
        return ("group_closed", "Ce groupe est fermé.")
    if group.who_can_post == WhoCanPost.STAFF:
        if not is_staff_member(user):
            return ("staff_only", "Seule l'équipe pédagogique peut publier dans ce groupe.")
        return None
    if is_staff_member(user) or is_member(user, group):
        return None
    return ("not_member", "Rejoignez le groupe pour publier.")


def readable_posts(user):
    qs = Post.objects.select_related("group", "author")
    if is_admin(user):
        return qs
    qs = qs.filter(group__in=visible_groups(user), deleted_at__isnull=True)
    own = Q(author_id=user.pk) if user and user.is_authenticated else Q(pk__in=[])
    return qs.filter(Q(is_hidden=False) | own)


def readable_comments(user):
    qs = Comment.objects.select_related("author", "post__group")
    if is_admin(user):
        return qs
    qs = qs.filter(post__in=readable_posts(user), deleted_at__isnull=True)
    own = Q(author_id=user.pk) if user and user.is_authenticated else Q(pk__in=[])
    return qs.filter(Q(is_hidden=False) | own)


# ============================================================ Présentation (confidentialité des auteurs)
def display_name(user, profile=None):
    if not user.is_active and user.email.endswith("@anonymise.invalid"):
        return "Compte supprimé"
    if user.role != Role.ETUDIANT or (profile is not None and profile.show_full_name):
        return user.full_name
    initial = (user.last_name or "")[:1]
    return f"{user.first_name} {initial}." if initial else user.first_name


ROLE_LABELS = {Role.FORMATEUR: "Formateur", Role.ADMIN: "Équipe", Role.SUPER_ADMIN: "Équipe"}


def author_cards(users, request=None):
    users = {u.pk: u for u in users}
    profiles = {p.user_id: p for p in MemberProfile.objects.filter(user_id__in=users)}
    levels = dict(UserStats.objects.filter(user_id__in=users).values_list("user_id", "level"))
    cards = {}
    for uid, u in users.items():
        avatar = None
        if u.avatar and request is not None:
            avatar = request.build_absolute_uri(u.avatar.url)
        cards[uid] = {
            "id": uid, "display_name": display_name(u, profiles.get(uid)), "avatar": avatar,
            "role": ROLE_LABELS.get(u.role), "level": levels.get(uid) if u.role == Role.ETUDIANT else None,
        }
    return cards


def reaction_maps(user, post_ids=(), comment_ids=()):
    def counts(field, ids):
        data = defaultdict(dict)
        for row in Reaction.objects.filter(**{f"{field}__in": ids}).order_by().values(field, "kind").annotate(n=Count("id")):
            data[row[field]][row["kind"]] = row["n"]
        return data

    def mine(field, ids):
        if not (user and user.is_authenticated):
            return {}
        return dict(Reaction.objects.filter(user=user, **{f"{field}__in": ids}).values_list(field, "kind"))

    return {
        "post_counts": counts("post_id", post_ids), "post_mine": mine("post_id", post_ids),
        "comment_counts": counts("comment_id", comment_ids), "comment_mine": mine("comment_id", comment_ids),
    }


def _reactions(counts):
    return {"total": sum(counts.values()), "by_kind": counts}


def moderation_fields(obj, open_reports):
    return {
        "is_hidden": obj.is_hidden, "hidden_reason": obj.hidden_reason or None,
        "deleted_at": obj.deleted_at, "delete_reason": obj.delete_reason or None, "open_reports": open_reports,
    }


def post_payloads(posts, user, request=None, admin=False):
    posts = list(posts)
    ids = [p.pk for p in posts]
    cards = author_cards([p.author for p in posts], request)
    maps = reaction_maps(user, post_ids=ids)
    comment_counts = dict(
        Comment.objects.filter(post_id__in=ids, deleted_at__isnull=True, is_hidden=False)
        .order_by().values("post_id").annotate(n=Count("id")).values_list("post_id", "n")
    )
    open_reports = {}
    if admin:
        open_reports = dict(
            Report.objects.filter(post_id__in=ids, status=ReportStatus.OPEN).order_by().values("post_id")
            .annotate(n=Count("id")).values_list("post_id", "n")
        )
    out = []
    for p in posts:
        data = {
            "id": p.pk, "group": {"id": p.group_id, "slug": p.group.slug, "name": p.group.name}, "author": cards[p.author_id],
            "title": p.title, "body": p.body, "created_at": p.created_at, "edited_at": p.edited_at,
            "is_pinned": p.is_pinned, "is_locked": p.is_locked, "comments_count": comment_counts.get(p.pk, 0),
            "reactions": _reactions(maps["post_counts"].get(p.pk, {})), "my_reaction": maps["post_mine"].get(p.pk),
            "is_mine": bool(user and user.is_authenticated and p.author_id == user.pk),
            "is_hidden": p.is_hidden,
        }
        if admin:
            data.update(moderation_fields(p, open_reports.get(p.pk, 0)))
        out.append(data)
    return out


def comment_payloads(comments, user, request=None, admin=False):
    comments = list(comments)
    ids = [c.pk for c in comments]
    cards = author_cards([c.author for c in comments], request)
    maps = reaction_maps(user, comment_ids=ids)
    open_reports = {}
    if admin:
        open_reports = dict(
            Report.objects.filter(comment_id__in=ids, status=ReportStatus.OPEN).order_by().values("comment_id")
            .annotate(n=Count("id")).values_list("comment_id", "n")
        )
    out = []
    for c in comments:
        data = {
            "id": c.pk, "post": c.post_id, "parent": c.parent_id, "author": cards[c.author_id], "body": c.body,
            "created_at": c.created_at, "edited_at": c.edited_at,
            "reactions": _reactions(maps["comment_counts"].get(c.pk, {})), "my_reaction": maps["comment_mine"].get(c.pk),
            "is_mine": bool(user and user.is_authenticated and c.author_id == user.pk), "is_hidden": c.is_hidden,
        }
        if admin:
            data.update(moderation_fields(c, open_reports.get(c.pk, 0)))
        out.append(data)
    return out


# ============================================================ Publication et interactions
def check_not_duplicate(model, user, body, **scope):
    if model.objects.filter(author=user, body=body, created_at__gte=timezone.now() - DUPLICATE_WINDOW, **scope).exists():
        raise conflict("duplicate_content", "Vous avez déjà publié ce message à l'instant.")


def create_post(user, group, title, body):
    denied = can_post_in(user, group)
    if denied:
        raise PermissionDenied({"code": denied[0], "detail": denied[1]})
    check_not_duplicate(Post, user, body, group=group)
    return Post.objects.create(author=user, group=group, title=title, body=body)


def create_comment(user, post, body, parent=None, request=None):
    if post.is_locked and not is_staff_member(user):
        raise conflict("post_locked", "Les commentaires sont fermés pour cette publication.")
    if parent is not None:
        if parent.post_id != post.pk or parent.parent_id is not None or parent.deleted_at is not None:
            raise ValidationError({"parent": "Réponse impossible à ce commentaire."})
    check_not_duplicate(Comment, user, body, post=post)
    comment = Comment.objects.create(author=user, post=post, body=body, parent=parent)
    name = display_name(user)
    link = f"/communaute/publications/{post.pk}"
    notified = set()
    if post.author_id != user.pk:
        notify(post.author, "COMMUNITY", "Nouveau commentaire", f"{name} a commenté votre publication.", link)
        notified.add(post.author_id)
    if parent is not None and parent.author_id not in notified and parent.author_id != user.pk:
        notify(parent.author, "COMMUNITY", "Nouvelle réponse", f"{name} a répondu à votre commentaire.", link)
    return comment


def set_reaction(user, target, kind):
    field = "post" if isinstance(target, Post) else "comment"
    reaction, _ = Reaction.objects.update_or_create(user=user, **{field: target}, defaults={"kind": kind})
    return reaction


def remove_reaction(user, target):
    field = "post" if isinstance(target, Post) else "comment"
    Reaction.objects.filter(user=user, **{field: target}).delete()


def open_reports_for(target):
    field = "post" if isinstance(target, Post) else "comment"
    return Report.objects.filter(**{field: target}, status=ReportStatus.OPEN)


def report_content(user, target, reason, details=""):
    if target.author_id == user.pk:
        raise ValidationError({"detail": "Vous ne pouvez pas signaler votre propre contenu."})
    field = "post" if isinstance(target, Post) else "comment"
    try:
        with transaction.atomic():
            report = Report.objects.create(reporter=user, reason=reason, details=details, **{field: target})
    except IntegrityError:
        raise conflict("already_reported", "Vous avez déjà signalé ce contenu.")
    distinct = open_reports_for(target).values("reporter").distinct().count()
    from accounts.models import User

    for admin in User.objects.filter(role__in=ADMIN_ROLES, is_active=True):
        notify(admin, "ADMIN", "Nouveau signalement", f"{report.get_reason_display()} — contenu #{target.pk}", f"/admin/community/reports/{report.pk}")
    if distinct >= AUTO_HIDE_REPORTS and not target.is_hidden:
        target.is_hidden, target.hidden_reason = True, "REPORTS"
        target.save(update_fields=["is_hidden", "hidden_reason"])
    return report


# ============================================================ Modération (administration)
def _label(target):
    return "publication" if isinstance(target, Post) else "commentaire"


def set_hidden(target, admin, hidden, request=None):
    target.is_hidden, target.hidden_reason = hidden, "MODERATION" if hidden else ""
    target.save(update_fields=["is_hidden", "hidden_reason"])
    log_action("community.hidden" if hidden else "community.unhidden", request, actor=admin, target=target)
    return target


def remove_content(target, admin, reason, request=None):
    if target.deleted_at is not None:
        raise ValidationError({"detail": "Ce contenu est déjà supprimé."})
    target.deleted_at, target.deleted_by, target.delete_reason = timezone.now(), admin, reason
    target.save(update_fields=["deleted_at", "deleted_by", "delete_reason"])
    notify(
        target.author, "ADMIN", "Contenu supprimé par la modération",
        f"Votre {_label(target)} a été supprimé(e) : {reason}", "/communaute/regles",
    )
    log_action("community.removed", request, actor=admin, target=target, metadata={"reason": reason, "author_id": target.author_id})
    return target


def restore_content(target, admin, request=None):
    if target.deleted_at is None:
        raise ValidationError({"detail": "Ce contenu n'est pas supprimé."})
    target.deleted_at, target.deleted_by, target.delete_reason = None, None, ""
    target.save(update_fields=["deleted_at", "deleted_by", "delete_reason"])
    log_action("community.restored", request, actor=admin, target=target)
    return target


def set_pinned(post, admin, pinned, request=None):
    if pinned:
        if Post.objects.filter(group=post.group, is_pinned=True, deleted_at__isnull=True).exclude(pk=post.pk).count() >= MAX_PINNED:
            raise conflict("too_many_pinned", f"{MAX_PINNED} publications épinglées maximum par groupe.")
        post.is_pinned, post.pinned_at = True, timezone.now()
    else:
        post.is_pinned, post.pinned_at = False, None
    post.save(update_fields=["is_pinned", "pinned_at"])
    log_action("community.pinned" if pinned else "community.unpinned", request, actor=admin, target=post)
    return post


def set_locked(post, admin, locked, request=None):
    post.is_locked = locked
    post.save(update_fields=["is_locked"])
    log_action("community.locked" if locked else "community.unlocked", request, actor=admin, target=post)
    return post


def resolve_reports(report, admin, outcome, note="", remove=False, request=None):
    """Traite d'un coup tous les signalements ouverts sur le même contenu."""
    target = report.post or report.comment
    reports = list(open_reports_for(target))
    if report.status != ReportStatus.OPEN:
        raise ValidationError({"detail": "Ce signalement est déjà traité."})
    status = ReportStatus.ACTION_TAKEN if outcome == "action_taken" else ReportStatus.DISMISSED
    now = timezone.now()
    for r in reports:
        r.status, r.handled_by, r.handled_at, r.resolution_note = status, admin, now, note
        r.save(update_fields=["status", "handled_by", "handled_at", "resolution_note"])
        notify(r.reporter, "COMMUNITY", "Signalement traité", "Merci : votre signalement a été examiné par la modération.", "/communaute")
    if status == ReportStatus.DISMISSED and target.is_hidden and target.hidden_reason == "REPORTS":
        set_hidden(target, admin, False, request)
    if remove and target.deleted_at is None:
        remove_content(target, admin, note or "Contenu contraire au règlement", request)
    log_action("community.report_resolved", request, actor=admin, target=report, metadata={"outcome": status, "removed": remove})
    return reports
