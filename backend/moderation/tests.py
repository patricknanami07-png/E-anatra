from datetime import timedelta
from decimal import Decimal

from django.utils import timezone

from accounts.models import Role
from accounts.tests import make_user
from audit.models import AuditLog
from courses.models import Enrollment
from learning.models import Notification
from learning.tests import LearningBase
from payments.models import PaymentMethod, Transaction

from . import services
from .models import Sanction


class ModerationBase(LearningBase):
    def setUp(self):
        super().setUp()
        self.course = self.build_course()

    def sanction(self, **extra):
        self.as_user(self.admin)
        data = {"user": self.student.pk, "level": "TEMPORARY", "scope": "COURSES", "reason": "SPAM", "duration_days": 7, **extra}
        return self.client.post("/api/admin/sanctions/", {k: v for k, v in data.items() if v is not None})

    def free_lesson_status(self, user=None):
        self.as_user(user or self.student)
        return self.client.get(f"/api/learn/lessons/{self.course.free_lesson.pk}/").status_code


class SanctionRulesTests(ModerationBase):
    def test_warning_is_recorded_but_blocks_nothing(self):
        res = self.sanction(level="WARNING", scope="COURSES", duration_days=None, details="Message insultant dans un groupe")
        self.assertEqual(res.status_code, 201, res.data)
        self.assertEqual((res.data["level"], res.data["scope"], res.data["is_active"]), ("WARNING", "", False))
        self.assertEqual(res.data["issued_by"], self.admin.full_name)
        self.assertEqual(self.free_lesson_status(), 200)
        mine = self.client.get("/api/me/restrictions/").data
        self.assertEqual((mine["warnings"], mine["restrictions"]), (1, []))
        history = self.client.get("/api/me/sanctions/").data["results"][0]
        self.assertEqual(history["level_label"], "Avertissement")
        self.assertNotIn("details", history)
        self.assertNotIn("issued_by", history)
        self.assertTrue(Notification.objects.filter(user=self.student, title="Avertissement").exists())
        log = AuditLog.objects.get(action="sanction.issued")
        self.assertEqual((log.actor, log.metadata["reason"]), (self.admin, "SPAM"))

    def test_temporary_courses_block(self):
        qz = self.make_quiz(self.course)
        self.assertEqual(self.sanction().status_code, 201)
        self.assertEqual(self.free_lesson_status(), 403)
        res = self.client.get(f"/api/learn/lessons/{self.course.free_lesson.pk}/")
        self.assertEqual(res.data["code"], "courses_blocked")
        self.assertFalse(res.data["permanent"])
        self.assertEqual(self.client.post(f"/api/catalog/courses/{self.course.slug}/enroll/").data["code"], "courses_blocked")
        self.assertEqual(self.client.post(f"/api/learn/assessments/{qz.a.pk}/start/").status_code, 403)
        self.assertEqual(self.client.post(f"/api/learn/lessons/{self.course.free_lesson.pk}/complete/").status_code, 403)
        # le reste du site reste utilisable
        self.assertEqual(self.client.get("/api/auth/me/").status_code, 200)
        self.assertEqual(self.client.get("/api/me/dashboard/").status_code, 200)
        info = self.client.get("/api/me/restrictions/").data["restrictions"][0]
        self.assertEqual((info["scope"], info["code"]), ("COURSES", "courses_blocked"))
        # l'équipe pédagogique n'est jamais bloquée
        self.assertEqual(self.free_lesson_status(self.teacher), 200)

    def test_community_block_does_not_touch_courses(self):
        self.assertEqual(self.sanction(scope="COMMUNITY").status_code, 201)
        self.assertEqual(self.free_lesson_status(), 200)
        self.assertIsNotNone(services.active_restriction(self.student, "COMMUNITY"))
        self.assertIsNone(services.active_restriction(self.student, "COURSES"))

    def test_account_suspension_blocks_everything_until_lifted(self):
        self.as_user(self.student)  # met en cache un jeton d'accès valide avant la suspension
        login = self.client.post("/api/auth/login/", {"email": "s@e.com", "password": "Str0ng-Passw0rd!x"})
        refresh = login.data["refresh"]
        res = self.sanction(scope="ACCOUNT", duration_days=3)
        self.assertEqual(res.status_code, 201, res.data)
        sid = res.data["id"]

        self.as_user(self.student)  # ancien jeton d'accès, encore techniquement valide
        blocked = self.client.get("/api/auth/me/")
        self.assertEqual((blocked.status_code, blocked.data["code"]), (401, "account_suspended"))
        self.client.credentials()
        self.assertEqual(self.client.post("/api/auth/refresh/", {"refresh": refresh}).status_code, 401)
        res = self.client.post("/api/auth/login/", {"email": "s@e.com", "password": "Str0ng-Passw0rd!x"})
        self.assertEqual((res.status_code, res.data["code"]), (401, "account_suspended"))
        self.assertNotIn("access", res.data)

        self.as_user(self.admin)
        lifted = self.client.post(f"/api/admin/sanctions/{sid}/lift/", {"reason": "Erreur d'appréciation"})
        self.assertEqual(lifted.status_code, 200, lifted.data)
        self.client.credentials()
        self.assertEqual(self.client.post("/api/auth/login/", {"email": "s@e.com", "password": "Str0ng-Passw0rd!x"}).status_code, 200)

    def test_permanent_needs_explicit_confirmation(self):
        no_confirm = self.sanction(level="PERMANENT", scope="COMMUNITY", duration_days=None)
        self.assertEqual(no_confirm.status_code, 400)
        self.assertFalse(Sanction.objects.exists())
        ok = self.sanction(level="PERMANENT", scope="COMMUNITY", duration_days=None, confirm=True)
        self.assertEqual(ok.status_code, 201, ok.data)
        self.assertIsNone(ok.data["ends_at"])
        again = self.sanction(level="PERMANENT", scope="COMMUNITY", duration_days=None, confirm=True)
        self.assertEqual((again.status_code, again.data["code"]), (409, "already_active"))
        self.as_user(self.student)
        self.assertTrue(self.client.get("/api/me/restrictions/").data["restrictions"][0]["permanent"])

    def test_input_validation(self):
        self.assertEqual(self.sanction(scope="").status_code, 400)                  # périmètre obligatoire
        self.assertEqual(self.sanction(duration_days=None).status_code, 400)        # durée obligatoire
        self.assertEqual(self.sanction(duration_days=0).status_code, 400)
        self.assertEqual(self.sanction(duration_days=400).status_code, 400)
        self.assertEqual(self.sanction(reason="AUTRE").status_code, 400)
        self.assertEqual(self.sanction(level="BAN").status_code, 400)
        self.assertEqual(self.sanction(user=self.teacher.pk).status_code, 400)      # jamais le personnel
        self.assertEqual(self.sanction(user=self.admin.pk).status_code, 400)
        self.assertFalse(Sanction.objects.exists())

    def test_every_reason_of_the_specification_exists(self):
        for reason in ("INSULTS", "HARASSMENT", "SPAM", "FRAUD", "IMPERSONATION", "FORBIDDEN_CONTENT", "DISRUPTION", "RULES_VIOLATION"):
            self.assertEqual(self.sanction(level="WARNING", reason=reason, duration_days=None).status_code, 201, reason)

    def test_lifting_keeps_the_history(self):
        sid = self.sanction().data["id"]
        self.assertEqual(self.client.post(f"/api/admin/sanctions/{sid}/lift/", {}).status_code, 400)  # motif obligatoire
        res = self.client.post(f"/api/admin/sanctions/{sid}/lift/", {"reason": "Excuses acceptées"})
        self.assertEqual((res.status_code, res.data["is_active"], res.data["lifted_by"]), (200, False, self.admin.full_name))
        self.assertEqual(res.data["lift_reason"], "Excuses acceptées")
        self.assertEqual(self.client.post(f"/api/admin/sanctions/{sid}/lift/", {"reason": "x"}).status_code, 400)
        self.assertEqual(self.free_lesson_status(), 200)
        self.as_user(self.admin)
        self.assertEqual(self.client.get(f"/api/admin/sanctions/?user={self.student.pk}").data["count"], 1)  # historique conservé
        self.assertTrue(Notification.objects.filter(user=self.student, title="Sanction levée").exists())
        self.assertTrue(AuditLog.objects.filter(action="sanction.lifted").exists())
        warning = self.sanction(level="WARNING", duration_days=None).data["id"]
        self.assertEqual(self.client.post(f"/api/admin/sanctions/{warning}/lift/", {"reason": "x"}).status_code, 400)

    def test_expired_suspension_no_longer_applies(self):
        self.sanction()
        Sanction.objects.update(ends_at=timezone.now() - timedelta(minutes=1))
        self.assertEqual(self.free_lesson_status(), 200)
        self.assertEqual(self.client.get("/api/me/restrictions/").data["restrictions"], [])

    def test_only_admins_manage_sanctions(self):
        for user in (self.student, self.teacher):
            self.as_user(user)
            self.assertEqual(self.client.get("/api/admin/sanctions/").status_code, 403)
            self.assertEqual(self.client.post("/api/admin/sanctions/", {"user": self.student.pk, "level": "WARNING", "reason": "SPAM"}).status_code, 403)
            self.assertEqual(self.client.get("/api/admin/students/").status_code, 403)

    def test_list_filters(self):
        s2 = make_user("s2@e.com")
        self.sanction(level="WARNING", duration_days=None, reason="INSULTS")
        self.sanction()
        self.sanction(user=s2.pk, level="PERMANENT", scope="ACCOUNT", reason="FRAUD", duration_days=None, confirm=True)
        count = lambda qs: self.client.get("/api/admin/sanctions/" + qs).data["count"]
        self.assertEqual((count(""), count("?level=WARNING"), count("?reason=FRAUD"), count(f"?user={s2.pk}")), (3, 1, 1, 1))
        self.assertEqual((count("?active=true"), count("?active=false")), (2, 1))


class StudentManagementTests(ModerationBase):
    def test_list_and_filters(self):
        s2, s3, s4 = make_user("s2@e.com"), make_user("s3@e.com"), make_user("s4@e.com", is_active=False)
        self.sanction(user=s2.pk, scope="ACCOUNT", duration_days=5)
        self.sanction(user=s3.pk, level="WARNING", duration_days=None)
        Enrollment.objects.create(user=self.student, course=self.course)
        self.as_user(self.admin)
        ids = lambda qs: sorted(r["id"] for r in self.client.get("/api/admin/students/" + qs).data["results"])
        self.assertEqual(ids(""), sorted([self.student.pk, s2.pk, s3.pk, s4.pk]))  # étudiants uniquement
        self.assertEqual(ids("?status=suspended"), [s2.pk])
        self.assertEqual(ids("?status=restricted"), [s2.pk])
        self.assertEqual(ids("?status=warned"), [s3.pk])
        self.assertEqual(ids("?status=inactive"), [s4.pk])
        self.assertEqual(ids("?status=active"), sorted([self.student.pk, s3.pk]))
        self.assertEqual(ids("?q=s2@"), [s2.pk])
        row = next(r for r in self.client.get("/api/admin/students/").data["results"] if r["id"] == self.student.pk)
        self.assertEqual((row["enrollments"], row["warnings"], row["restricted"]), (1, 0, False))
        self.assertNotIn("password", row)

    def test_student_profile_progress_and_history(self):
        Enrollment.objects.create(user=self.student, course=self.course)
        self.as_user(self.student)
        self.client.post(f"/api/learn/lessons/{self.course.free_lesson.pk}/complete/")
        self.sanction(level="WARNING", duration_days=None, details="Note interne")
        self.sanction(scope="COMMUNITY")
        res = self.client.get(f"/api/admin/students/{self.student.pk}/")
        self.assertEqual(res.status_code, 200, res.data)
        d = res.data
        self.assertEqual(d["progress"][0]["percent"], 50)
        self.assertEqual(len(d["sanctions"]), 2)
        self.assertIn("Note interne", [s["details"] for s in d["sanctions"]])
        self.assertEqual([r["scope"] for r in d["active_restrictions"]], ["COMMUNITY"])
        self.assertEqual(d["recent_lessons"][0]["completed"], True)
        self.assertGreaterEqual(d["xp"]["total"], 10)
        self.assertEqual(self.client.get(f"/api/admin/students/{self.teacher.pk}/").status_code, 404)  # pas un étudiant

        activity = self.client.get(f"/api/admin/students/{self.student.pk}/activity/")
        self.assertEqual(activity.status_code, 200)
        self.assertIn("auth.login_success", [a["action"] for a in activity.data["results"]])

    def test_account_deletion_rules(self):
        url = f"/api/admin/students/{self.student.pk}/delete-account/"
        self.as_user(self.admin)
        self.assertEqual(self.client.post(url, {"reason": "Demande RGPD"}).status_code, 400)          # confirmation
        self.assertEqual(self.client.post(url, {"confirm": True}).status_code, 400)                  # motif
        method = PaymentMethod.objects.create(name="MVola")
        pending = Transaction.objects.create(
            user=self.student, course=self.course, amount=Decimal("100"), currency="MGA", method=method, method_name="MVola", reference="R"
        )
        res = self.client.post(url, {"confirm": True, "reason": "Demande RGPD"})
        self.assertEqual(res.status_code, 400)  # paiement en attente
        Transaction.objects.filter(pk=pending.pk).update(status="CONFIRMED")
        self.sanction(level="WARNING", duration_days=None)
        self.as_user(self.admin)
        res = self.client.post(url, {"confirm": True, "reason": "Demande RGPD"})
        self.assertEqual(res.status_code, 204)
        self.student.refresh_from_db()
        self.assertFalse(self.student.is_active)
        self.assertTrue(self.student.email.startswith("supprime-"))
        self.assertTrue(Transaction.objects.filter(pk=pending.pk).exists())  # conservation des justificatifs
        self.assertEqual(Sanction.objects.filter(user=self.student).count(), 1)
        self.assertTrue(AuditLog.objects.filter(action="student.account_deleted").exists())
        self.assertEqual(self.client.post(f"/api/admin/students/{self.teacher.pk}/delete-account/", {"confirm": True, "reason": "x"}).status_code, 404)
        self.assertEqual(self.student.role, Role.ETUDIANT)
