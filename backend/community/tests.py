from datetime import timedelta

from django.core.management import call_command
from django.utils import timezone

from accounts.models import Role
from accounts.tests import make_user
from audit.models import AuditLog
from courses.models import School
from learning.models import Notification, NotificationSettings
from learning.services import award_xp
from learning.tests import LearningBase
from moderation.models import Sanction

from .models import Comment, Group, Membership, Post, Report, ReportStatus


class CommunityBase(LearningBase):
    def setUp(self):
        super().setUp()
        self.general = Group.objects.create(name="Général", slug="general")
        self.private = Group.objects.create(name="Privé", slug="prive", visibility="MEMBERS")
        self.announce = Group.objects.create(name="Annonces", slug="annonces", who_can_post="STAFF")
        self.s2 = make_user("s2@e.com")
        self.s3 = make_user("s3@e.com")
        self.s4 = make_user("s4@e.com")

    def join(self, user, slug="general"):
        Membership.objects.get_or_create(user=user, group=Group.objects.get(slug=slug))

    def post(self, user=None, group="general", body="Bonjour à tous", **extra):
        if user is not None:
            self.as_user(user)
        return self.client.post("/api/community/posts/", {"group": group, "body": body, **extra})

    def make_post(self, user=None, group="general", body="Un message", **extra):
        user = user or self.student
        self.join(user, group) if user.role == Role.ETUDIANT else None
        return self.post(user, group, body, **extra).data["id"]

    def comment(self, user, post_id, body="Un commentaire", **extra):
        self.as_user(user)
        return self.client.post(f"/api/community/posts/{post_id}/comments/", {"body": body, **extra})


class GroupTests(CommunityBase):
    def test_group_visibility(self):
        self.client.credentials()
        anonymous = self.client.get("/api/community/groups/")
        self.assertEqual(anonymous.status_code, 200)
        self.assertEqual(sorted(g["slug"] for g in anonymous.data), ["annonces", "general"])
        self.assertTrue(all(not g["is_member"] and not g["can_post"] for g in anonymous.data))
        self.assertEqual(self.client.get("/api/community/groups/prive/").status_code, 404)
        self.join(self.student, "prive")
        self.as_user(self.student)
        mine = self.client.get("/api/community/groups/")
        self.assertEqual(sorted(g["slug"] for g in mine.data), ["annonces", "general", "prive"])
        self.assertEqual(self.client.get("/api/community/groups/prive/").data["is_member"], True)
        self.as_user(self.s2)
        self.assertEqual(self.client.get("/api/community/groups/prive/").status_code, 404)
        self.as_user(self.admin)
        self.assertEqual(self.client.get("/api/community/groups/prive/").status_code, 200)

    def test_join_and_leave(self):
        self.client.credentials()
        self.assertEqual(self.client.post("/api/community/groups/general/join/").status_code, 401)
        self.as_user(self.student)
        self.assertEqual(self.client.post("/api/community/groups/general/join/").status_code, 201)
        self.assertEqual(self.client.post("/api/community/groups/general/join/").status_code, 200)
        group = self.client.get("/api/community/groups/general/").data
        self.assertEqual((group["is_member"], group["can_post"], group["members_count"]), (True, True, 1))
        self.assertEqual(self.client.post("/api/community/groups/prive/join/").status_code, 404)  # invisible : sur invitation
        self.assertEqual(self.client.post("/api/community/groups/general/leave/").data["member"], False)
        self.assertFalse(Membership.objects.exists())
        self.assertEqual(self.client.post("/api/community/groups/inconnu/join/").status_code, 404)

    def test_seed_creates_general_announcements_and_one_group_per_school(self):
        School.objects.create(name="École de Test", slug="ecole-test")
        Group.objects.all().delete()
        call_command("seed_community", verbosity=0)
        call_command("seed_community", verbosity=0)
        names = sorted(Group.objects.values_list("name", flat=True))
        self.assertEqual(names, sorted(["Annonces", "Général", "Freelance", "École de Test"]))
        self.assertEqual(Group.objects.get(name="Annonces").who_can_post, "STAFF")
        self.assertEqual(Group.objects.get(name="Freelance").school.slug, "freelance")

    def test_admin_manages_groups_and_invitations(self):
        self.as_user(self.teacher)
        self.assertEqual(self.client.post("/api/admin/community/groups/", {"name": "X"}).status_code, 403)
        self.as_user(self.admin)
        res = self.client.post("/api/admin/community/groups/", {"name": "Équipe Trading", "visibility": "MEMBERS", "school": self.school.pk})
        self.assertEqual(res.status_code, 201, res.data)
        self.assertEqual(res.data["slug"], "equipe-trading")
        gid = res.data["id"]
        self.assertEqual(self.client.patch(f"/api/admin/community/groups/{gid}/", {"description": "Entraide"}).status_code, 200)
        self.assertEqual(self.client.post(f"/api/admin/community/groups/{gid}/add-member/", {"user": self.student.pk}).status_code, 201)
        self.assertEqual(self.client.post(f"/api/admin/community/groups/{gid}/add-member/", {"user": 99999}).status_code, 400)
        self.as_user(self.student)
        self.assertEqual(self.client.get("/api/community/groups/equipe-trading/").status_code, 200)
        self.as_user(self.admin)
        self.client.post(f"/api/admin/community/groups/{gid}/remove-member/", {"user": self.student.pk})
        self.as_user(self.student)
        self.assertEqual(self.client.get("/api/community/groups/equipe-trading/").status_code, 404)
        self.as_user(self.admin)
        self.post(group="general")
        self.assertEqual(self.client.delete(f"/api/admin/community/groups/{gid}/").status_code, 400)           # confirmation
        self.assertEqual(self.client.delete(f"/api/admin/community/groups/{gid}/?confirm=true").status_code, 204)
        self.assertEqual(self.client.delete(f"/api/admin/community/groups/{self.general.pk}/?confirm=true").status_code, 400)  # contient des posts


class PostTests(CommunityBase):
    def test_posting_rules(self):
        self.client.credentials()
        self.assertEqual(self.client.post("/api/community/posts/", {"group": "general", "body": "x"}).status_code, 401)
        res = self.post(self.student)
        self.assertEqual((res.status_code, res.data["code"]), (403, "not_member"))
        self.join(self.student)
        res = self.post(self.student, title="Mon premier message")
        self.assertEqual(res.status_code, 201, res.data)
        self.assertEqual((res.data["author"]["display_name"], res.data["is_mine"], res.data["reactions"]["total"]), ("Test U.", True, 0))
        self.assertEqual((res.data["group"]["slug"], res.data["title"], res.data["comments_count"]), ("general", "Mon premier message", 0))

    def test_staff_only_group_and_staff_without_membership(self):
        self.join(self.student, "annonces")
        res = self.post(self.student, "annonces")
        self.assertEqual((res.status_code, res.data["code"]), (403, "staff_only"))
        self.assertEqual(self.post(self.teacher, "annonces", "Nouveau cours !").status_code, 201)
        self.assertEqual(self.post(self.admin, "general", "Bienvenue").data["author"]["role"], "Équipe")
        self.assertEqual(self.post(self.teacher, "general", "Bonjour").data["author"]["role"], "Formateur")

    def test_validation(self):
        self.join(self.student)
        self.assertEqual(self.post(self.student, body="   ").status_code, 400)
        self.assertEqual(self.post(self.student, body="x" * 5001).status_code, 400)
        self.assertEqual(self.post(self.student, group="inconnu").status_code, 400)
        self.assertEqual(self.post(self.student, title="t" * 201).status_code, 400)
        Group.objects.filter(pk=self.general.pk).update(is_active=False)
        self.assertEqual(self.post(self.student).status_code, 400)

    def test_duplicate_message_is_refused(self):
        self.join(self.student)
        self.assertEqual(self.post(self.student, body="Même message").status_code, 201)
        res = self.post(self.student, body="Même message")
        self.assertEqual((res.status_code, res.data["code"]), (409, "duplicate_content"))

    def test_feed_filters_ordering_and_pagination(self):
        a = self.make_post(self.student, body="Premier sujet Python")
        b = self.make_post(self.student, body="Deuxième sujet Excel")
        c = self.make_post(self.s2, body="Troisième sujet Python", title="Astuce")
        self.join(self.student, "annonces")
        self.post(self.teacher, "annonces", "Annonce officielle")
        self.as_user(self.student)
        feed = self.client.get("/api/community/posts/")
        self.assertEqual(feed.status_code, 200)
        ids = lambda qs: [p["id"] for p in self.client.get("/api/community/posts/" + qs).data["results"]]
        self.assertEqual(ids("?group=general"), [c, b, a])
        self.assertEqual(ids("?group=general&ordering=oldest"), [a, b, c])
        self.assertEqual(ids("?group=general&q=excel"), [b])
        self.assertEqual(ids("?group=general&q=astuce"), [c])
        self.assertEqual(ids(f"?group=general&author={self.s2.pk}"), [c])
        self.assertEqual(len(ids("")), 4)
        self.assertIn("count", feed.data)

    def test_popular_ordering_and_pinned_first(self):
        a = self.make_post(self.student, body="Peu populaire")
        b = self.make_post(self.student, body="Très populaire")
        for user in (self.s2, self.s3):
            self.as_user(user)
            self.client.post(f"/api/community/posts/{b}/react/", {"kind": "LIKE"})
        self.as_user(self.admin)
        self.client.post(f"/api/admin/community/posts/{a}/pin/")
        self.as_user(self.student)
        self.assertEqual([p["id"] for p in self.client.get("/api/community/posts/?group=general").data["results"]], [a, b])  # épinglé d'abord
        self.assertTrue(self.client.get("/api/community/posts/?group=general").data["results"][0]["is_pinned"])
        self.assertEqual([p["id"] for p in self.client.get("/api/community/posts/?ordering=popular").data["results"]], [a, b])
        self.assertEqual([p["id"] for p in self.client.get("/api/community/posts/?pinned=true").data["results"]], [a])

    def test_public_reading_and_members_only_groups(self):
        public_post = self.make_post(self.student)
        self.join(self.student, "prive")
        private_post = self.post(self.student, "prive", "Message privé").data["id"]
        self.client.credentials()
        feed = [p["id"] for p in self.client.get("/api/community/posts/").data["results"]]
        self.assertEqual(feed, [public_post])
        self.assertEqual(self.client.get(f"/api/community/posts/{private_post}/").status_code, 404)
        self.assertEqual(self.client.get(f"/api/community/posts/{public_post}/").status_code, 200)
        self.as_user(self.s2)
        self.assertEqual(self.client.get(f"/api/community/posts/{private_post}/").status_code, 404)
        self.as_user(self.student)
        self.assertEqual(self.client.get(f"/api/community/posts/{private_post}/").status_code, 200)
        self.as_user(self.admin)
        self.assertEqual(self.client.get(f"/api/community/posts/{private_post}/").status_code, 200)

    def test_edit_and_delete_own_post(self):
        pid = self.make_post(self.student, body="Version 1")
        self.as_user(self.student)
        res = self.client.patch(f"/api/community/posts/{pid}/", {"body": "Version 2", "title": "Titre"})
        self.assertEqual((res.status_code, res.data["body"], res.data["title"]), (200, "Version 2", "Titre"))
        self.assertIsNotNone(res.data["edited_at"])
        self.assertEqual(self.client.patch(f"/api/community/posts/{pid}/", {}).status_code, 400)
        self.as_user(self.s2)
        self.assertEqual(self.client.patch(f"/api/community/posts/{pid}/", {"body": "Piraté"}).status_code, 403)
        self.assertEqual(self.client.delete(f"/api/community/posts/{pid}/").status_code, 403)
        self.as_user(self.student)
        self.assertEqual(self.client.delete(f"/api/community/posts/{pid}/").status_code, 204)
        self.assertEqual(self.client.get(f"/api/community/posts/{pid}/").status_code, 404)
        self.assertEqual(self.client.get("/api/community/posts/").data["count"], 0)
        self.assertEqual(Post.objects.get(pk=pid).delete_reason, "Supprimé par son auteur")  # la preuve reste en base


class CommentTests(CommunityBase):
    def setUp(self):
        super().setUp()
        self.pid = self.make_post(self.student)

    def test_comments_replies_and_notifications(self):
        res = self.comment(self.s2, self.pid, "Merci pour ce partage")
        self.assertEqual(res.status_code, 201, res.data)
        cid = res.data["id"]
        self.assertTrue(Notification.objects.filter(user=self.student, title="Nouveau commentaire", kind="COMMUNITY").exists())
        reply = self.comment(self.s3, self.pid, "Je confirme", parent=cid)
        self.assertEqual((reply.status_code, reply.data["parent"]), (201, cid))
        self.assertTrue(Notification.objects.filter(user=self.s2, title="Nouvelle réponse").exists())
        self.assertEqual(self.comment(self.s3, self.pid, "Réponse à une réponse", parent=reply.data["id"]).status_code, 400)
        other_post = self.make_post(self.s4, body="Autre sujet")
        self.assertEqual(self.comment(self.s3, other_post, "Mauvais parent", parent=cid).status_code, 400)
        self.assertEqual(self.comment(self.s3, self.pid, "x", parent=99999).status_code, 400)

        self.client.credentials()
        tree = self.client.get(f"/api/community/posts/{self.pid}/comments/")
        self.assertEqual(tree.status_code, 200)
        self.assertEqual(tree.data["count"], 1)  # seuls les commentaires de premier niveau sont paginés
        top = tree.data["results"][0]
        self.assertEqual((top["body"], [r["body"] for r in top["replies"]]), ("Merci pour ce partage", ["Je confirme"]))
        self.assertEqual(top["author"]["display_name"], "Test U.")
        self.assertEqual(self.client.get(f"/api/community/posts/{self.pid}/").data["comments_count"], 2)

    def test_author_does_not_notify_himself(self):
        self.comment(self.student, self.pid, "Je précise")
        self.assertFalse(Notification.objects.filter(user=self.student, title="Nouveau commentaire").exists())

    def test_comment_requires_login_and_valid_body(self):
        self.client.credentials()
        self.assertEqual(self.client.post(f"/api/community/posts/{self.pid}/comments/", {"body": "x"}).status_code, 401)
        self.assertEqual(self.comment(self.s2, self.pid, "   ").status_code, 400)
        self.assertEqual(self.comment(self.s2, self.pid, "x" * 2001).status_code, 400)
        self.assertEqual(self.comment(self.s2, 99999).status_code, 404)

    def test_duplicate_comment_is_refused(self):
        self.assertEqual(self.comment(self.s2, self.pid, "Spam").status_code, 201)
        self.assertEqual(self.comment(self.s2, self.pid, "Spam").status_code, 409)

    def test_locked_post_closes_comments_for_students_only(self):
        self.as_user(self.admin)
        self.client.post(f"/api/admin/community/posts/{self.pid}/lock/")
        res = self.comment(self.s2, self.pid)
        self.assertEqual((res.status_code, res.data["code"]), (409, "post_locked"))
        self.assertEqual(self.comment(self.teacher, self.pid, "Réponse officielle").status_code, 201)
        self.as_user(self.admin)
        self.client.post(f"/api/admin/community/posts/{self.pid}/unlock/")
        self.assertEqual(self.comment(self.s2, self.pid, "Maintenant possible").status_code, 201)

    def test_edit_and_delete_own_comment(self):
        cid = self.comment(self.s2, self.pid, "Avant").data["id"]
        self.as_user(self.s2)
        res = self.client.patch(f"/api/community/comments/{cid}/", {"body": "Après"})
        self.assertEqual((res.status_code, res.data["body"]), (200, "Après"))
        self.as_user(self.s3)
        self.assertEqual(self.client.patch(f"/api/community/comments/{cid}/", {"body": "Piraté"}).status_code, 403)
        self.as_user(self.s2)
        self.assertEqual(self.client.delete(f"/api/community/comments/{cid}/").status_code, 204)
        self.assertEqual(self.client.get(f"/api/community/posts/{self.pid}/").data["comments_count"], 0)
        self.assertEqual(self.client.get(f"/api/community/posts/{self.pid}/comments/").data["count"], 0)
        self.assertEqual(self.client.patch(f"/api/community/comments/{cid}/", {"body": "Retour"}).status_code, 404)

    def test_notification_preference_is_respected(self):
        NotificationSettings.objects.update_or_create(user=self.student, defaults={"notify_community": False})
        self.comment(self.s2, self.pid)
        self.assertFalse(Notification.objects.filter(user=self.student, kind="COMMUNITY").exists())


class ReactionTests(CommunityBase):
    def test_reactions_on_posts_and_comments(self):
        pid = self.make_post(self.student)
        cid = self.comment(self.s2, pid).data["id"]
        self.as_user(self.s3)
        self.assertEqual(self.client.post(f"/api/community/posts/{pid}/react/", {"kind": "LIKE"}).status_code, 200)
        self.client.post(f"/api/community/posts/{pid}/react/", {"kind": "LOVE"})       # remplace la précédente
        self.as_user(self.s4)
        self.client.post(f"/api/community/posts/{pid}/react/", {"kind": "LOVE"})
        post = self.client.get(f"/api/community/posts/{pid}/").data
        self.assertEqual(post["reactions"], {"total": 2, "by_kind": {"LOVE": 2}})
        self.assertEqual(post["my_reaction"], "LOVE")
        self.assertEqual(self.client.post(f"/api/community/posts/{pid}/react/", {"kind": "BOF"}).status_code, 400)
        self.assertEqual(self.client.delete(f"/api/community/posts/{pid}/react/").status_code, 204)
        self.assertEqual(self.client.get(f"/api/community/posts/{pid}/").data["reactions"]["total"], 1)
        self.assertIsNone(self.client.get(f"/api/community/posts/{pid}/").data["my_reaction"])

        self.assertEqual(self.client.post(f"/api/community/comments/{cid}/react/", {"kind": "THANKS"}).status_code, 200)
        comments = self.client.get(f"/api/community/posts/{pid}/comments/").data["results"]
        self.assertEqual((comments[0]["reactions"]["total"], comments[0]["my_reaction"]), (1, "THANKS"))
        self.client.credentials()
        self.assertEqual(self.client.post(f"/api/community/posts/{pid}/react/", {"kind": "LIKE"}).status_code, 401)


class PrivacyTests(CommunityBase):
    def test_display_names_follow_privacy_settings(self):
        pid = self.make_post(self.student)
        self.as_user(self.s2)
        get = lambda: self.client.get(f"/api/community/posts/{pid}/").data["author"]["display_name"]
        self.assertEqual(get(), "Test U.")
        self.as_user(self.student)
        self.assertEqual(self.client.get("/api/community/me/profile/").data, {"show_full_name": False, "show_bio": True, "show_stats": True})
        self.assertEqual(self.client.patch("/api/community/me/profile/", {"show_full_name": True}).data["show_full_name"], True)
        self.as_user(self.s2)
        self.assertEqual(get(), "Test User")
        tid = self.make_post(self.teacher, body="Message formateur")
        self.assertEqual(self.client.get(f"/api/community/posts/{tid}/").data["author"]["display_name"], "Test User")  # le personnel est toujours identifié
        self.student.anonymize()
        self.assertEqual(get(), "Compte supprimé")

    def test_member_profile_respects_choices(self):
        User = type(self.student)
        User.objects.filter(pk=self.student.pk).update(bio="Étudiant en freelance")
        award_xp(self.student, 120, "TEST", "t", 1)
        pid = self.make_post(self.student)
        self.as_user(self.s2)
        res = self.client.get(f"/api/community/members/{self.student.pk}/")
        self.assertEqual(res.status_code, 200, res.data)
        self.assertEqual((res.data["bio"], res.data["stats"]["xp"], res.data["stats"]["posts"], res.data["display_name"]), ("Étudiant en freelance", 120, 1, "Test U."))
        self.assertNotIn("email", res.data)
        self.as_user(self.student)
        self.client.patch("/api/community/me/profile/", {"show_bio": False, "show_stats": False})
        self.as_user(self.s2)
        res = self.client.get(f"/api/community/members/{self.student.pk}/")
        self.assertEqual((res.data["bio"], res.data["stats"]), (None, None))
        self.client.credentials()
        self.assertEqual(self.client.get(f"/api/community/members/{self.student.pk}/").status_code, 401)
        self.assertEqual(self.client.get("/api/community/members/99999/").status_code, 404)
        self.assertEqual(pid, Post.objects.get().pk)


class ReportAndModerationTests(CommunityBase):
    def setUp(self):
        super().setUp()
        self.pid = self.make_post(self.student, body="Message litigieux")

    def report(self, user, pid=None, reason="SPAM", **extra):
        self.as_user(user)
        return self.client.post(f"/api/community/posts/{pid or self.pid}/report/", {"reason": reason, **extra})

    def test_report_rules(self):
        self.assertEqual(self.report(self.s2, details="Publicité répétée").status_code, 201)
        self.assertTrue(Notification.objects.filter(user=self.admin, title="Nouveau signalement").exists())
        self.assertEqual(self.report(self.student).status_code, 400)                                   # son propre contenu
        res = self.report(self.s2)
        self.assertEqual((res.status_code, res.data["code"]), (409, "already_reported"))
        self.assertEqual(self.report(self.s3, reason="AUTRE").status_code, 400)
        self.client.credentials()
        self.assertEqual(self.client.post(f"/api/community/posts/{self.pid}/report/", {"reason": "SPAM"}).status_code, 401)
        cid = self.comment(self.s3, self.pid, "Commentaire douteux").data["id"]
        self.as_user(self.s4)
        self.assertEqual(self.client.post(f"/api/community/comments/{cid}/report/", {"reason": "INSULTS"}).status_code, 201)
        self.assertEqual(Report.objects.filter(comment_id=cid).count(), 1)

    def test_auto_hide_after_three_distinct_reports_then_dismissal_restores(self):
        for user in (self.s2, self.s3):
            self.report(user)
        self.assertFalse(Post.objects.get(pk=self.pid).is_hidden)
        self.report(self.s4)
        post = Post.objects.get(pk=self.pid)
        self.assertEqual((post.is_hidden, post.hidden_reason), (True, "REPORTS"))
        self.as_user(self.s2)
        self.assertEqual(self.client.get(f"/api/community/posts/{self.pid}/").status_code, 404)
        self.assertEqual(self.client.get("/api/community/posts/").data["count"], 0)
        self.as_user(self.student)
        mine = self.client.get(f"/api/community/posts/{self.pid}/")
        self.assertEqual((mine.status_code, mine.data["is_hidden"]), (200, True))      # l'auteur voit son contenu masqué

        self.as_user(self.admin)
        report_id = self.client.get("/api/admin/community/reports/").data["results"][0]["id"]
        res = self.client.post(f"/api/admin/community/reports/{report_id}/resolve/", {"outcome": "dismissed", "note": "Rien d'anormal"})
        self.assertEqual((res.status_code, res.data["status"]), (200, "DISMISSED"), res.data)
        self.assertFalse(Post.objects.get(pk=self.pid).is_hidden)
        self.assertEqual(Report.objects.filter(status=ReportStatus.OPEN).count(), 0)  # tous traités d'un coup
        self.assertTrue(Notification.objects.filter(user=self.s2, title="Signalement traité").exists())
        self.assertEqual(self.client.post(f"/api/admin/community/reports/{report_id}/resolve/", {"outcome": "dismissed"}).status_code, 400)

    def test_resolving_with_content_removal(self):
        self.report(self.s2, reason="INSULTS")
        self.as_user(self.admin)
        listing = self.client.get("/api/admin/community/reports/?status=OPEN")
        self.assertEqual(listing.data["count"], 1)
        item = listing.data["results"][0]
        self.assertEqual((item["target"]["body"], item["target"]["type"], item["reporter"]["name"]), ("Message litigieux", "post", "Test User"))
        rid = item["id"]
        self.assertEqual(self.client.post(f"/api/admin/community/reports/{rid}/resolve/", {"outcome": "dismissed", "remove_content": True}).status_code, 400)
        res = self.client.post(f"/api/admin/community/reports/{rid}/resolve/", {"outcome": "action_taken", "note": "Insultes", "remove_content": True})
        self.assertEqual((res.status_code, res.data["status"]), (200, "ACTION_TAKEN"), res.data)
        self.assertIsNotNone(res.data["target"]["deleted_at"])
        self.assertTrue(Notification.objects.filter(user=self.student, title="Contenu supprimé par la modération").exists())
        self.assertTrue(AuditLog.objects.filter(action="community.removed", actor=self.admin).exists())
        self.as_user(self.s3)
        self.assertEqual(self.client.get(f"/api/community/posts/{self.pid}/").status_code, 404)
        self.as_user(self.admin)
        self.assertEqual(self.client.get("/api/admin/community/reports/?status=OPEN").data["count"], 0)
        self.assertEqual(self.client.get("/api/admin/community/reports/?status=ACTION_TAKEN").data["count"], 1)

    def test_moderation_actions_on_posts(self):
        base = f"/api/admin/community/posts/{self.pid}"
        self.as_user(self.admin)
        self.assertTrue(self.client.post(f"{base}/hide/").data["is_hidden"])
        self.assertEqual(self.client.post(f"{base}/hide/").data["hidden_reason"], "MODERATION")
        self.assertFalse(self.client.post(f"{base}/unhide/").data["is_hidden"])
        self.assertEqual(self.client.post(f"{base}/remove/", {}).status_code, 400)                       # motif obligatoire
        res = self.client.post(f"{base}/remove/", {"reason": "Contenu interdit"})
        self.assertEqual((res.status_code, res.data["delete_reason"]), (200, "Contenu interdit"))
        self.assertEqual(self.client.post(f"{base}/remove/", {"reason": "x"}).status_code, 400)
        self.assertEqual(self.client.get("/api/admin/community/posts/?status=deleted").data["count"], 1)
        self.assertIsNone(self.client.post(f"{base}/restore/").data["deleted_at"])
        self.assertEqual(self.client.post(f"{base}/restore/").status_code, 400)
        self.as_user(self.s2)
        self.assertEqual(self.client.get(f"/api/community/posts/{self.pid}/").status_code, 200)

    def test_pin_limit(self):
        ids = [self.make_post(self.student, body=f"Message épinglable {i}") for i in range(4)]
        self.as_user(self.admin)
        for pid in ids[:3]:
            self.assertTrue(self.client.post(f"/api/admin/community/posts/{pid}/pin/").data["is_pinned"])
        res = self.client.post(f"/api/admin/community/posts/{ids[3]}/pin/")
        self.assertEqual((res.status_code, res.data["code"]), (409, "too_many_pinned"))
        self.client.post(f"/api/admin/community/posts/{ids[0]}/unpin/")
        self.assertEqual(self.client.post(f"/api/admin/community/posts/{ids[3]}/pin/").status_code, 200)

    def test_moderation_actions_on_comments(self):
        cid = self.comment(self.s2, self.pid, "Commentaire à modérer").data["id"]
        base = f"/api/admin/community/comments/{cid}"
        self.as_user(self.admin)
        self.assertTrue(self.client.post(f"{base}/hide/").data["is_hidden"])
        self.as_user(self.s3)
        self.assertEqual(self.client.get(f"/api/community/posts/{self.pid}/comments/").data["count"], 0)
        self.as_user(self.admin)
        self.client.post(f"{base}/unhide/")
        res = self.client.post(f"{base}/remove/", {"reason": "Insulte"})
        self.assertIsNotNone(res.data["deleted_at"])
        self.assertTrue(Notification.objects.filter(user=self.s2, title="Contenu supprimé par la modération").exists())
        self.assertEqual(self.client.get("/api/admin/community/comments/?status=deleted").data["count"], 1)
        self.assertIsNone(self.client.post(f"{base}/restore/").data["deleted_at"])
        self.assertEqual(Comment.objects.get(pk=cid).author, self.s2)

    def test_admin_list_filters(self):
        self.comment(self.s2, self.pid, "Réponse")
        self.report(self.s2)
        other = self.make_post(self.s3, body="Sujet tranquille")
        self.as_user(self.admin)
        ids = lambda qs: sorted(p["id"] for p in self.client.get("/api/admin/community/posts/" + qs).data["results"])
        self.assertEqual(ids("?reported=true"), [self.pid])
        self.assertEqual(ids(f"?author={self.s3.pk}"), [other])
        self.assertEqual(ids("?q=tranquille"), [other])
        self.assertEqual(ids("?status=visible"), sorted([self.pid, other]))
        self.assertEqual(ids("?group=general"), sorted([self.pid, other]))
        first = self.client.get(f"/api/admin/community/posts/{self.pid}/").data
        self.assertEqual((first["open_reports"], first["comments_count"]), (1, 1))
        self.assertEqual(self.client.get("/api/admin/community/reports/?kind=post").data["count"], 1)
        self.assertEqual(self.client.get("/api/admin/community/reports/?kind=comment").data["count"], 0)

    def test_admin_endpoints_are_admin_only(self):
        for user in (self.student, self.teacher):
            self.as_user(user)
            for path in ("posts/", "comments/", "reports/", "groups/"):
                self.assertEqual(self.client.get(f"/api/admin/community/{path}").status_code, 403, path)
            self.assertEqual(self.client.post(f"/api/admin/community/posts/{self.pid}/remove/", {"reason": "x"}).status_code, 403)
        self.client.credentials()
        self.assertEqual(self.client.get("/api/admin/community/reports/").status_code, 401)

    def test_dashboard_counts_open_reports(self):
        self.report(self.s2)
        self.as_user(self.admin)
        self.assertEqual(self.client.get("/api/admin/dashboard/").data["pending"]["open_reports"], 1)


class SanctionAndLimitTests(CommunityBase):
    def test_community_sanction_closes_the_community_but_not_courses(self):
        pid = self.make_post(self.student)
        sanction = Sanction.objects.create(
            user=self.student, level="TEMPORARY", scope="COMMUNITY", reason="INSULTS", ends_at=timezone.now() + timedelta(days=3)
        )
        self.as_user(self.student)
        for method, path in (("get", "/api/community/groups/"), ("get", "/api/community/posts/"), ("get", f"/api/community/posts/{pid}/"),
                             ("post", "/api/community/groups/general/join/")):
            res = getattr(self.client, method)(path)
            self.assertEqual((res.status_code, res.data["code"]), (403, "community_blocked"), path)
        self.assertEqual(self.post(self.student, body="Je contourne").status_code, 403)
        self.assertEqual(self.client.post(f"/api/community/posts/{pid}/react/", {"kind": "LIKE"}).status_code, 403)
        self.assertEqual(self.client.get(f"/api/learn/lessons/{self.build_course().free_lesson.pk}/").status_code, 200)  # formations intactes
        self.client.credentials()
        self.assertEqual(self.client.get("/api/community/posts/").status_code, 200)  # lecture publique sans compte
        Sanction.objects.filter(pk=sanction.pk).update(lifted_at=timezone.now())
        self.as_user(self.student)
        self.assertEqual(self.client.get("/api/community/posts/").status_code, 200)

    def test_posting_rate_limit(self):
        self.join(self.student)
        self.as_user(self.student)
        codes = [self.client.post("/api/community/posts/", {"group": "general", "body": f"Message numéro {i}"}).status_code for i in range(31)]
        self.assertEqual(codes[:30], [201] * 30)
        self.assertEqual(codes[30], 429)
