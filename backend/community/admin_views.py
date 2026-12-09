from django.db.models import Count, Q
from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from accounts.permissions import IsAdminRole
from audit.services import log_action
from courses.studio import require_confirm

from . import services
from .models import Comment, Group, Membership, Post, Report, ReportStatus
from .serializers import AdminGroupSerializer, ReasonSerializer, ResolveSerializer


class AdminGroupViewSet(viewsets.ModelViewSet):
    serializer_class = AdminGroupSerializer
    permission_classes = [IsAdminRole]
    pagination_class = None
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_queryset(self):
        return Group.objects.annotate(
            members_count=Count("memberships", distinct=True),
            posts_count=Count("posts", filter=Q(posts__deleted_at__isnull=True), distinct=True),
        )

    def perform_create(self, serializer):
        log_action("community_group.created", self.request, target=serializer.save())

    def perform_update(self, serializer):
        log_action("community_group.updated", self.request, target=serializer.save())

    def _member(self, request):
        from accounts.models import User

        user = User.objects.filter(pk=request.data.get("user") if str(request.data.get("user", "")).isdigit() else 0, is_active=True).first()
        if user is None:
            raise ValidationError({"user": "Utilisateur introuvable."})
        return user

    @action(detail=True, methods=["post"], url_path="add-member")
    def add_member(self, request, pk=None):
        """Indispensable pour les groupes réservés aux membres : l'admin y invite les utilisateurs."""
        group, user = self.get_object(), self._member(request)
        _, created = Membership.objects.get_or_create(user=user, group=group)
        log_action("community_group.member_added", request, target=group, metadata={"user_id": user.pk})
        return Response({"member": True}, status=201 if created else 200)

    @action(detail=True, methods=["post"], url_path="remove-member")
    def remove_member(self, request, pk=None):
        group, user = self.get_object(), self._member(request)
        Membership.objects.filter(user=user, group=group).delete()
        log_action("community_group.member_removed", request, target=group, metadata={"user_id": user.pk})
        return Response({"member": False})

    def destroy(self, request, *args, **kwargs):
        group = self.get_object()
        require_confirm(request)
        if group.posts.exists():
            raise ValidationError({"detail": "Ce groupe contient des publications : désactivez-le plutôt que de le supprimer."})
        log_action("community_group.deleted", request, target=group)
        group.delete()
        return Response(status=204)


class _ModerationFilters:
    def filtered(self, qs):
        p = self.request.query_params
        status = p.get("status")
        if status == "visible":
            qs = qs.filter(deleted_at__isnull=True, is_hidden=False)
        elif status == "hidden":
            qs = qs.filter(deleted_at__isnull=True, is_hidden=True)
        elif status == "deleted":
            qs = qs.filter(deleted_at__isnull=False)
        if p.get("author", "").isdigit():
            qs = qs.filter(author_id=int(p["author"]))
        if p.get("reported") == "true":
            qs = qs.filter(reports__status=ReportStatus.OPEN).distinct()
        q = p.get("q", "").strip()
        if q:
            qs = qs.filter(Q(body__icontains=q) | Q(author__email__icontains=q))
        return qs


class AdminPostViewSet(_ModerationFilters, mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    permission_classes = [IsAdminRole]

    def get_queryset(self):
        qs = Post.objects.select_related("group", "author")
        if self.request.query_params.get("group"):
            qs = qs.filter(group__slug=self.request.query_params["group"])
        return self.filtered(qs).order_by("-created_at", "-id")

    def list(self, request, *args, **kwargs):
        page = self.paginate_queryset(self.get_queryset())
        return self.get_paginated_response(services.post_payloads(page, request.user, request, admin=True))

    def retrieve(self, request, *args, **kwargs):
        return Response(services.post_payloads([self.get_object()], request.user, request, admin=True)[0])

    def _answer(self, post):
        post.refresh_from_db()
        return Response(services.post_payloads([post], self.request.user, self.request, admin=True)[0])

    @action(detail=True, methods=["post"])
    def hide(self, request, pk=None):
        return self._answer(services.set_hidden(self.get_object(), request.user, True, request))

    @action(detail=True, methods=["post"])
    def unhide(self, request, pk=None):
        return self._answer(services.set_hidden(self.get_object(), request.user, False, request))

    @action(detail=True, methods=["post"])
    def remove(self, request, pk=None):
        data = ReasonSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        return self._answer(services.remove_content(self.get_object(), request.user, data.validated_data["reason"], request))

    @action(detail=True, methods=["post"])
    def restore(self, request, pk=None):
        return self._answer(services.restore_content(self.get_object(), request.user, request))

    @action(detail=True, methods=["post"])
    def pin(self, request, pk=None):
        return self._answer(services.set_pinned(self.get_object(), request.user, True, request))

    @action(detail=True, methods=["post"])
    def unpin(self, request, pk=None):
        return self._answer(services.set_pinned(self.get_object(), request.user, False, request))

    @action(detail=True, methods=["post"])
    def lock(self, request, pk=None):
        return self._answer(services.set_locked(self.get_object(), request.user, True, request))

    @action(detail=True, methods=["post"])
    def unlock(self, request, pk=None):
        return self._answer(services.set_locked(self.get_object(), request.user, False, request))


class AdminCommentViewSet(_ModerationFilters, mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    permission_classes = [IsAdminRole]

    def get_queryset(self):
        qs = Comment.objects.select_related("author", "post__group")
        if self.request.query_params.get("post", "").isdigit():
            qs = qs.filter(post_id=int(self.request.query_params["post"]))
        return self.filtered(qs).order_by("-created_at", "-id")

    def list(self, request, *args, **kwargs):
        page = self.paginate_queryset(self.get_queryset())
        return self.get_paginated_response(services.comment_payloads(page, request.user, request, admin=True))

    def retrieve(self, request, *args, **kwargs):
        return Response(services.comment_payloads([self.get_object()], request.user, request, admin=True)[0])

    def _answer(self, comment):
        comment.refresh_from_db()
        return Response(services.comment_payloads([comment], self.request.user, self.request, admin=True)[0])

    @action(detail=True, methods=["post"])
    def hide(self, request, pk=None):
        return self._answer(services.set_hidden(self.get_object(), request.user, True, request))

    @action(detail=True, methods=["post"])
    def unhide(self, request, pk=None):
        return self._answer(services.set_hidden(self.get_object(), request.user, False, request))

    @action(detail=True, methods=["post"])
    def remove(self, request, pk=None):
        data = ReasonSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        return self._answer(services.remove_content(self.get_object(), request.user, data.validated_data["reason"], request))

    @action(detail=True, methods=["post"])
    def restore(self, request, pk=None):
        return self._answer(services.restore_content(self.get_object(), request.user, request))


class AdminReportViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    permission_classes = [IsAdminRole]

    def get_queryset(self):
        qs = Report.objects.select_related("reporter", "post__group", "post__author", "comment__author", "comment__post", "handled_by")
        p = self.request.query_params
        status = p.get("status", "OPEN")
        if status in ReportStatus.values:
            qs = qs.filter(status=status)
        if p.get("reason"):
            qs = qs.filter(reason=p["reason"])
        if p.get("kind") == "post":
            qs = qs.filter(post__isnull=False)
        elif p.get("kind") == "comment":
            qs = qs.filter(comment__isnull=False)
        return qs

    def _payload(self, report, request):
        target = report.post or report.comment
        kind = "post" if report.post_id else "comment"
        card = services.author_cards([target.author], request)[target.author_id]
        group = target.group if kind == "post" else target.post.group
        return {
            "id": report.pk, "status": report.status, "reason": report.reason, "reason_label": report.get_reason_display(),
            "details": report.details, "created_at": report.created_at,
            "reporter": {"id": report.reporter_id, "name": report.reporter.full_name},
            "handled_by": report.handled_by.full_name if report.handled_by else None,
            "handled_at": report.handled_at, "resolution_note": report.resolution_note,
            "target": {
                "type": kind, "id": target.pk, "body": target.body, "author": card, "group": {"slug": group.slug, "name": group.name},
                "post_id": target.pk if kind == "post" else target.post_id, "is_hidden": target.is_hidden,
                "hidden_reason": target.hidden_reason or None, "deleted_at": target.deleted_at,
                "open_reports": services.open_reports_for(target).count(),
            },
        }

    def list(self, request, *args, **kwargs):
        page = self.paginate_queryset(self.get_queryset())
        return self.get_paginated_response([self._payload(r, request) for r in page])

    def retrieve(self, request, *args, **kwargs):
        return Response(self._payload(self.get_object(), request))

    @action(detail=True, methods=["post"])
    def resolve(self, request, pk=None):
        report = self.get_object()
        data = ResolveSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        v = data.validated_data
        if v["remove_content"] and v["outcome"] != "action_taken":
            raise ValidationError({"remove_content": "La suppression exige l'issue « action_taken »."})
        services.resolve_reports(report, request.user, v["outcome"], v.get("note", ""), v["remove_content"], request)
        report.refresh_from_db()
        return Response(self._payload(report, request))

