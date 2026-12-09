from django.conf import settings
from django.db import models
from django.db.models import Q

from courses.models import School


class Visibility(models.TextChoices):
    PUBLIC = "PUBLIC", "Public (lisible par tous)"
    MEMBERS = "MEMBERS", "Réservé aux membres du groupe"


class WhoCanPost(models.TextChoices):
    MEMBERS = "MEMBERS", "Tous les membres"
    STAFF = "STAFF", "Équipe pédagogique uniquement (annonces)"


class ReactionKind(models.TextChoices):
    LIKE = "LIKE", "J'aime"
    LOVE = "LOVE", "J'adore"
    HELPFUL = "HELPFUL", "Utile"
    THANKS = "THANKS", "Merci"


class ReportReason(models.TextChoices):
    SPAM = "SPAM", "Spam"
    INSULTS = "INSULTS", "Insultes"
    HARASSMENT = "HARASSMENT", "Harcèlement"
    FORBIDDEN_CONTENT = "FORBIDDEN_CONTENT", "Contenu interdit"
    IMPERSONATION = "IMPERSONATION", "Usurpation d'identité"
    FRAUD = "FRAUD", "Fraude / arnaque"
    OTHER = "OTHER", "Autre"


class ReportStatus(models.TextChoices):
    OPEN = "OPEN", "À traiter"
    ACTION_TAKEN = "ACTION_TAKEN", "Mesure prise"
    DISMISSED = "DISMISSED", "Sans suite"


class Group(models.Model):
    name = models.CharField(max_length=120)
    slug = models.SlugField(max_length=140, unique=True)
    description = models.TextField(blank=True)
    school = models.ForeignKey(School, null=True, blank=True, on_delete=models.SET_NULL, related_name="groups")
    visibility = models.CharField(max_length=10, choices=Visibility.choices, default=Visibility.PUBLIC)
    who_can_post = models.CharField(max_length=10, choices=WhoCanPost.choices, default=WhoCanPost.MEMBERS)
    is_active = models.BooleanField(default=True)
    order = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["order", "name"]

    def __str__(self):
        return self.name


class Membership(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="group_memberships")
    group = models.ForeignKey(Group, on_delete=models.CASCADE, related_name="memberships")
    joined_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "group"], name="uniq_group_membership")]


class MemberProfile(models.Model):
    """Règles de confidentialité de chaque membre dans la communauté."""

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="community_profile")
    show_full_name = models.BooleanField(default=False)  # sinon « Prénom N. »
    show_bio = models.BooleanField(default=True)
    show_stats = models.BooleanField(default=True)


class ModeratedContent(models.Model):
    """Champs communs aux publications et commentaires (suppression douce : la preuve reste pour la modération)."""

    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    body = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    edited_at = models.DateTimeField(null=True, blank=True)
    is_hidden = models.BooleanField(default=False)
    hidden_reason = models.CharField(max_length=12, blank=True)  # REPORTS (auto) ou MODERATION
    deleted_at = models.DateTimeField(null=True, blank=True)
    deleted_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    delete_reason = models.TextField(blank=True)

    class Meta:
        abstract = True


class Post(ModeratedContent):
    group = models.ForeignKey(Group, on_delete=models.PROTECT, related_name="posts")
    title = models.CharField(max_length=200, blank=True)
    is_pinned = models.BooleanField(default=False)
    pinned_at = models.DateTimeField(null=True, blank=True)
    is_locked = models.BooleanField(default=False)

    class Meta:
        ordering = ["-is_pinned", "-created_at", "-id"]


class Comment(ModeratedContent):
    post = models.ForeignKey(Post, on_delete=models.CASCADE, related_name="comments")
    parent = models.ForeignKey("self", null=True, blank=True, on_delete=models.CASCADE, related_name="replies")

    class Meta:
        ordering = ["created_at", "id"]


class Reaction(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="reactions")
    post = models.ForeignKey(Post, null=True, blank=True, on_delete=models.CASCADE, related_name="reactions")
    comment = models.ForeignKey(Comment, null=True, blank=True, on_delete=models.CASCADE, related_name="reactions")
    kind = models.CharField(max_length=10, choices=ReactionKind.choices)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(post__isnull=False, comment__isnull=True) | Q(post__isnull=True, comment__isnull=False),
                name="reaction_post_xor_comment",
            ),
            models.UniqueConstraint(fields=["user", "post"], condition=Q(post__isnull=False), name="uniq_reaction_per_post"),
            models.UniqueConstraint(fields=["user", "comment"], condition=Q(comment__isnull=False), name="uniq_reaction_per_comment"),
        ]


class Report(models.Model):
    reporter = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="reports_made")
    post = models.ForeignKey(Post, null=True, blank=True, on_delete=models.CASCADE, related_name="reports")
    comment = models.ForeignKey(Comment, null=True, blank=True, on_delete=models.CASCADE, related_name="reports")
    reason = models.CharField(max_length=20, choices=ReportReason.choices)
    details = models.TextField(blank=True)
    status = models.CharField(max_length=15, choices=ReportStatus.choices, default=ReportStatus.OPEN, db_index=True)
    handled_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    handled_at = models.DateTimeField(null=True, blank=True)
    resolution_note = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.CheckConstraint(
                condition=Q(post__isnull=False, comment__isnull=True) | Q(post__isnull=True, comment__isnull=False),
                name="report_post_xor_comment",
            ),
            models.UniqueConstraint(
                fields=["reporter", "post"], condition=Q(status="OPEN", post__isnull=False), name="uniq_open_report_per_post"
            ),
            models.UniqueConstraint(
                fields=["reporter", "comment"], condition=Q(status="OPEN", comment__isnull=False), name="uniq_open_report_per_comment"
            ),
        ]
