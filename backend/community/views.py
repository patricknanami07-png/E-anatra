from django.db.models import Count, Q
from django.utils import timezone
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import BasePermission, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import Role, User
from learning.models import UserBadge, UserStats
from moderation.services import active_restriction, restriction_payload

from . import services
from .models import MemberProfile, Membership, Post
from .serializers import (
    CommentInputSerializer, CommentUpdateSerializer, PostInputSerializer, PostUpdateSerializer,
    ProfileSettingsSerializer, ReactionInputSerializer, ReportInputSerializer,
)


class CommunityAccess(BasePermission):
    """Une sanction « communauté » (ou « compte entier ») ferme tout l'espace communautaire à l'étudiant concerné."""

    def has_permission(self, request, view):
        user = request.user
        if user and user.is_authenticated:
            sanction = active_restriction(user, "COMMUNITY")
            if sanction is not None:
                raise PermissionDenied(restriction_payload(sanction))
        return True


def group_payload(group, user, member_ids=frozenset(), counts=None):
    counts = counts or {}
    denied = services.can_post_in(user, group) if user and user.is_authenticated else ("auth_required", "")
    return {
        "id": group.pk, "slug": group.slug, "name": group.name, "description": group.description,
        "school": {"slug": group.school.slug, "name": group.school.name} if group.school_id else None,
        "visibility": group.visibility, "who_can_post": group.who_can_post,
        "members_count": counts.get("members", 0), "posts_count": counts.get("posts", 0),
        "is_member": group.pk in member_ids, "can_post": denied is None,
    }


def group_counts(group_ids):
    members = dict(Membership.objects.filter(group_id__in=group_ids).values("group_id").annotate(n=Count("id")).order_by().values_list("group_id", "n"))
    posts = dict(
        Post.objects.filter(group_id__in=group_ids, deleted_at__isnull=True, is_hidden=False)
        .values("group_id").annotate(n=Count("id")).order_by().values_list("group_id", "n")
    )
    return {gid: {"members": members.get(gid, 0), "posts": posts.get(gid, 0)} for gid in group_ids}


# ============================================================ Groupes
class GroupViewSet(viewsets.ViewSet):
    lookup_field = "slug"

    def get_permissions(self):
        if self.action in ("join", "leave"):
            return [IsAuthenticated(), CommunityAccess()]
        return [CommunityAccess()]

    def _payloads(self, request, groups):
        groups = list(groups)
        ids = [g.pk for g in groups]
        counts = group_counts(ids)
        mine = set()
        if request.user.is_authenticated:
            mine = set(Membership.objects.filter(user=request.user, group_id__in=ids).values_list("group_id", flat=True))
        return [group_payload(g, request.user, mine, counts[g.pk]) for g in groups]

    def list(self, request):
        groups = services.visible_groups(request.user).select_related("school")
        return Response(self._payloads(request, groups))

    def retrieve(self, request, slug=None):
        group = _get_group(request, slug)
        return Response(self._payloads(request, [group])[0])

    @action(detail=True, methods=["post"])
    def join(self, request, slug=None):
        group = _get_group(request, slug)
        _, created = Membership.objects.get_or_create(user=request.user, group=group)
        return Response({"member": True}, status=201 if created else 200)

    @action(detail=True, methods=["post"])
    def leave(self, request, slug=None):
        group = _get_group(request, slug)
        Membership.objects.filter(user=request.user, group=group).delete()
        return Response({"member": False})


def _get_group(request, slug):
    from django.http import Http404

    group = services.visible_groups(request.user).select_related("school").filter(slug=slug).first()
    if group is None:
        raise Http404
    return group


# ============================================================ Publications
ORDERINGS = {"recent": ("-is_pinned", "-created_at", "-id"), "oldest": ("-is_pinned", "created_at", "id")}


class PostViewSet(viewsets.ViewSet):
    def get_permissions(self):
        if self.action in ("list", "retrieve") or (self.action == "comments" and self.request.method == "GET"):
            return [CommunityAccess()]
        return [IsAuthenticated(), CommunityAccess()]

    def get_throttles(self):
        scope = None
        if self.action == "create":
            scope = "community_post"
        elif self.action == "comments" and self.request.method == "POST":
            scope = "community_comment"
        elif self.action == "report":
            scope = "community_report"
        self.throttle_scope = scope
        return super().get_throttles()

    # --- lecture
    def list(self, request):
        qs = services.readable_posts(request.user)
        p = request.query_params
        if p.get("group"):
            qs = qs.filter(group__slug=p["group"])
        if p.get("author", "").isdigit():
            qs = qs.filter(author_id=int(p["author"]))
        q = p.get("q", "").strip()
        if q:
            qs = qs.filter(Q(title__icontains=q) | Q(body__icontains=q))
        if p.get("pinned") == "true":
            qs = qs.filter(is_pinned=True)
        if p.get("ordering") == "popular":
            qs = qs.annotate(score=Count("reactions", distinct=True) + Count("comments", distinct=True)).order_by("-is_pinned", "-score", "-created_at", "-id")
        else:
            qs = qs.order_by(*ORDERINGS.get(p.get("ordering"), ORDERINGS["recent"]))
        paginator = _paginator()
        page = paginator.paginate_queryset(qs, request, view=self)
        return paginator.get_paginated_response(services.post_payloads(page, request.user, request))

    def retrieve(self, request, pk=None):
        post = _get_post(request, pk)
        return Response(services.post_payloads([post], request.user, request)[0])

    # --- écriture
    def create(self, request):
        data = PostInputSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        v = data.validated_data
        post = services.create_post(request.user, v["group"], v.get("title", ""), v["body"])
        return Response(services.post_payloads([post], request.user, request)[0], status=201)

    def partial_update(self, request, pk=None):
        post = _get_post(request, pk)
        _require_author(request, post)
        data = PostUpdateSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        if not data.validated_data:
            raise ValidationError({"detail": "Rien à modifier."})
        for field, value in data.validated_data.items():
            setattr(post, field, value)
        post.edited_at = timezone.now()
        post.save(update_fields=[*data.validated_data.keys(), "edited_at"])
        return Response(services.post_payloads([post], request.user, request)[0])

    def destroy(self, request, pk=None):
        post = _get_post(request, pk)
        _require_author(request, post)
        post.deleted_at, post.deleted_by, post.delete_reason = timezone.now(), request.user, "Supprimé par son auteur"
        post.save(update_fields=["deleted_at", "deleted_by", "delete_reason"])
        return Response(status=204)

    # --- commentaires
    @action(detail=True, methods=["get", "post"])
    def comments(self, request, pk=None):
        post = _get_post(request, pk)
        if request.method == "POST":
            data = CommentInputSerializer(data=request.data)
            data.is_valid(raise_exception=True)
            parent = None
            if data.validated_data.get("parent"):
                parent = services.readable_comments(request.user).filter(pk=data.validated_data["parent"]).first()
                if parent is None:
                    raise ValidationError({"parent": "Commentaire introuvable."})
            comment = services.create_comment(request.user, post, data.validated_data["body"], parent, request)
            return Response(services.comment_payloads([comment], request.user, request)[0], status=201)
        top = services.readable_comments(request.user).filter(post=post, parent__isnull=True)
        paginator = _paginator()
        page = paginator.paginate_queryset(top, request, view=self)
        replies = list(services.readable_comments(request.user).filter(parent__in=[c.pk for c in page]))
        payloads = services.comment_payloads(list(page) + replies, request.user, request)
        by_id = {c["id"]: c for c in payloads}
        for c in payloads:
            c["replies"] = []
        for c in payloads:
            if c["parent"] in by_id:
                by_id[c["parent"]]["replies"].append(c)
        return paginator.get_paginated_response([by_id[c.pk] for c in page])

    # --- réactions et signalements
    @action(detail=True, methods=["post", "delete"])
    def react(self, request, pk=None):
        return _react(request, _get_post(request, pk))

    @action(detail=True, methods=["post"])
    def report(self, request, pk=None):
        return _report(request, _get_post(request, pk))


class CommentViewSet(viewsets.ViewSet):
    permission_classes = [IsAuthenticated, CommunityAccess]

    def get_throttles(self):
        self.throttle_scope = "community_report" if self.action == "report" else None
        return super().get_throttles()

    def _comment(self, request, pk):
        from django.http import Http404

        comment = services.readable_comments(request.user).filter(pk=pk).first()
        if comment is None:
            raise Http404
        return comment

    def partial_update(self, request, pk=None):
        comment = self._comment(request, pk)
        _require_author(request, comment)
        data = CommentUpdateSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        comment.body, comment.edited_at = data.validated_data["body"], timezone.now()
        comment.save(update_fields=["body", "edited_at"])
        return Response(services.comment_payloads([comment], request.user, request)[0])

    def destroy(self, request, pk=None):
        comment = self._comment(request, pk)
        _require_author(request, comment)
        comment.deleted_at, comment.deleted_by, comment.delete_reason = timezone.now(), request.user, "Supprimé par son auteur"
        comment.save(update_fields=["deleted_at", "deleted_by", "delete_reason"])
        return Response(status=204)

    @action(detail=True, methods=["post", "delete"])
    def react(self, request, pk=None):
        return _react(request, self._comment(request, pk))

    @action(detail=True, methods=["post"])
    def report(self, request, pk=None):
        return _report(request, self._comment(request, pk))


def _get_post(request, pk):
    from django.http import Http404

    post = services.readable_posts(request.user).filter(pk=pk).first() if str(pk).isdigit() else None
    if post is None:
        raise Http404
    return post


def _require_author(request, obj):
    if obj.author_id != request.user.pk:
        raise PermissionDenied("Seul l'auteur peut modifier ou supprimer ce contenu.")
    if obj.deleted_at is not None:
        raise ValidationError({"detail": "Ce contenu est supprimé."})


def _paginator():
    from rest_framework.pagination import PageNumberPagination

    return PageNumberPagination()


def _react(request, target):
    if request.method == "DELETE":
        services.remove_reaction(request.user, target)
        return Response(status=204)
    data = ReactionInputSerializer(data=request.data)
    data.is_valid(raise_exception=True)
    services.set_reaction(request.user, target, data.validated_data["kind"])
    return Response({"kind": data.validated_data["kind"]})


def _report(request, target):
    data = ReportInputSerializer(data=request.data)
    data.is_valid(raise_exception=True)
    services.report_content(request.user, target, data.validated_data["reason"], data.validated_data.get("details", ""))
    return Response({"detail": "Signalement envoyé à la modération. Merci."}, status=201)


# ============================================================ Profils des membres
class MemberView(APIView):
    permission_classes = [IsAuthenticated, CommunityAccess]

    def get(self, request, pk):
        from django.http import Http404

        user = User.objects.filter(pk=pk, is_active=True).first()
        if user is None or user.email.endswith("@anonymise.invalid"):
            raise Http404
        profile = MemberProfile.objects.filter(user=user).first()
        card = services.author_cards([user], request)[user.pk]
        data = {**card, "joined_at": user.date_joined, "bio": None, "stats": None}
        if user.role != Role.ETUDIANT or profile is None or profile.show_bio:
            data["bio"] = user.bio or None
        if user.role == Role.ETUDIANT and (profile is None or profile.show_stats):
            stats = UserStats.objects.filter(user=user).first()
            data["stats"] = {
                "xp": stats.total_xp if stats else 0, "badges": UserBadge.objects.filter(user=user).count(),
                "posts": Post.objects.filter(author=user, deleted_at__isnull=True, is_hidden=False, group__visibility="PUBLIC").count(),
            }
        return Response(data)


class MyCommunityProfileView(APIView):
    permission_classes = [IsAuthenticated]

    def _data(self, profile):
        return {"show_full_name": profile.show_full_name, "show_bio": profile.show_bio, "show_stats": profile.show_stats}

    def get(self, request):
        profile, _ = MemberProfile.objects.get_or_create(user=request.user)
        return Response(self._data(profile))

    def patch(self, request):
        profile, _ = MemberProfile.objects.get_or_create(user=request.user)
        data = ProfileSettingsSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        for field, value in data.validated_data.items():
            setattr(profile, field, value)
        profile.save()
        return Response(self._data(profile))

