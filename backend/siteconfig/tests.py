import shutil
import tempfile
from datetime import timedelta
from decimal import Decimal
from io import BytesIO

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.utils import timezone
from PIL import Image

from accounts.models import Role
from accounts.tests import make_user
from audit.models import AuditLog
from certificates.models import Certificate
from courses.models import CourseStatus, Enrollment
from learning.models import Attempt, CourseCompletion, Notification
from learning.tests import LearningBase
from moderation.models import Sanction
from payments.models import PaymentMethod, Transaction

from .models import ContactMessage, SiteSettings


def png():
    buffer = BytesIO()
    Image.new("RGB", (4, 4), "blue").save(buffer, "PNG")
    return buffer.getvalue()


class SettingsTests(LearningBase):
    def setUp(self):
        super().setUp()
        self.super_admin = make_user("super@e.com", Role.SUPER_ADMIN)

    def test_public_settings_have_defaults_and_hide_internal_fields(self):
        res = self.client.get("/api/public/settings/")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["academy_name"], "Académie")
        self.assertIn("construisez votre avenir professionnel", res.data["slogan"])
        self.assertEqual((res.data["enabled_languages"], res.data["default_language"]), (["fr"], "fr"))
        for private in ("login_max_attempts", "login_lock_minutes", "notify_admins_payments", "terms_of_service"):
            self.assertNotIn(private, res.data)

    def test_admin_updates_branding_and_public_page_follows(self):
        media = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, media, ignore_errors=True)
        self.as_user(self.teacher)
        self.assertEqual(self.client.get("/api/admin/settings/").status_code, 403)
        self.client.credentials()
        self.assertEqual(self.client.get("/api/admin/settings/").status_code, 401)
        self.as_user(self.admin)
        res = self.client.patch("/api/admin/settings/", {
            "academy_name": "Académie Nirina", "slogan": "Apprenez.", "primary_color": "#112233", "contact_email": "contact@exemple.mg",
            "contact_phone": "+261 34 00 000 00", "address": "Antananarivo",
            "social_links": {"facebook": "https://facebook.com/academie", "youtube": "https://youtube.com/@academie"},
            "enabled_languages": ["fr", "mg"], "default_language": "mg",
        })
        self.assertEqual(res.status_code, 200, res.data)
        with override_settings(MEDIA_ROOT=media):
            logo = self.client.patch("/api/admin/settings/", {"logo": SimpleUploadedFile("logo.png", png())}, format="multipart")
        self.assertEqual(logo.status_code, 200, logo.data)
        self.client.credentials()
        public = self.client.get("/api/public/settings/").data
        self.assertEqual((public["academy_name"], public["primary_color"], public["default_language"]), ("Académie Nirina", "#112233", "mg"))
        self.assertEqual(public["social_links"]["facebook"], "https://facebook.com/academie")
        self.assertIn("/media/site/", public["logo"])
        self.assertTrue(AuditLog.objects.filter(action="settings.updated").exists())

    def test_settings_validation(self):
        self.as_user(self.admin)
        bad = [
            {"primary_color": "rouge"},
            {"secondary_color": "#12345"},
            {"social_links": {"facebook": "javascript:alert(1)"}},
            {"social_links": {"myspace": "https://x.com"}},
            {"social_links": ["https://x.com"]},
            {"enabled_languages": ["fr", "de"]},
            {"enabled_languages": []},
            {"enabled_languages": ["fr"], "default_language": "en"},
            {"contact_email": "pas-un-email"},
        ]
        for payload in bad:
            self.assertEqual(self.client.patch("/api/admin/settings/", payload).status_code, 400, payload)
        self.assertEqual(SiteSettings.load().academy_name, "Académie")

    def test_legal_texts_and_update_date(self):
        self.as_user(self.admin)
        self.assertIsNone(self.client.get("/api/public/legal/").data["legal_updated_at"])
        self.client.patch("/api/admin/settings/", {"academy_name": "Nouveau nom"})
        self.assertIsNone(self.client.get("/api/public/legal/").data["legal_updated_at"])
        self.client.patch("/api/admin/settings/", {"terms_of_service": "Conditions…", "privacy_policy": "Confidentialité…", "community_rules": "Règlement…"})
        self.client.credentials()
        legal = self.client.get("/api/public/legal/").data
        self.assertEqual((legal["terms_of_service"], legal["community_rules"]), ("Conditions…", "Règlement…"))
        self.assertIsNotNone(legal["legal_updated_at"])

    def test_security_settings_are_reserved_to_the_super_admin(self):
        self.as_user(self.admin)
        res = self.client.patch("/api/admin/settings/", {"login_max_attempts": 3, "registrations_open": False, "academy_name": "X"})
        self.assertEqual(res.status_code, 200)
        site = SiteSettings.load()
        self.assertEqual((site.login_max_attempts, site.registrations_open, site.academy_name), (5, True, "X"))
        self.as_user(self.super_admin)
        self.assertEqual(self.client.patch("/api/admin/settings/", {"login_max_attempts": 2}).status_code, 400)
        self.assertEqual(self.client.patch("/api/admin/settings/", {"login_lock_minutes": 5000}).status_code, 400)
        self.assertEqual(self.client.patch("/api/admin/settings/", {"login_max_attempts": 3, "login_lock_minutes": 30}).status_code, 200)

    def test_login_lock_threshold_comes_from_the_settings(self):
        SiteSettings.objects.update_or_create(pk=1, defaults={"login_max_attempts": 3})
        target = make_user("cible@e.com")
        self.client.credentials()
        for _ in range(3):
            self.client.post("/api/auth/login/", {"email": "cible@e.com", "password": "mauvais"})
        target.refresh_from_db()
        self.assertTrue(target.is_locked())

    def test_registrations_can_be_closed(self):
        SiteSettings.objects.update_or_create(pk=1, defaults={"registrations_open": False})
        payload = {"email": "new@e.com", "first_name": "N", "last_name": "U", "password": "Str0ng-Passw0rd!x", "accept_terms": True}
        res = self.client.post("/api/auth/register/", payload)
        self.assertEqual((res.status_code, res.data["code"]), (403, "registrations_closed"))
        self.assertEqual(self.client.post("/api/auth/login/", {"email": "s@e.com", "password": "Str0ng-Passw0rd!x"}).status_code, 200)
        self.assertFalse(self.client.get("/api/public/settings/").data["registrations_open"])
        SiteSettings.objects.update(registrations_open=True)
        self.assertEqual(self.client.post("/api/auth/register/", payload).status_code, 201)

    def test_admin_notification_preferences(self):
        course = self.build_course(status=CourseStatus.DRAFT)
        SiteSettings.objects.update_or_create(pk=1, defaults={"notify_admins_course_reviews": False})
        self.as_user(self.teacher)
        self.client.post(f"/api/studio/courses/{course.pk}/submit/")
        self.assertFalse(Notification.objects.filter(user=self.admin, title="Formation à valider").exists())
        SiteSettings.objects.update(notify_admins_course_reviews=True)
        self.as_user(self.admin)
        self.client.post(f"/api/studio/courses/{course.pk}/reject/", {"note": "Incomplet"})
        self.as_user(self.teacher)
        self.client.post(f"/api/studio/courses/{course.pk}/submit/")
        self.assertTrue(Notification.objects.filter(user=self.admin, title="Formation à valider").exists())


class PublicContentTests(LearningBase):
    def test_faq(self):
        self.as_user(self.admin)
        a = self.client.post("/api/admin/faq/", {"question": "Comment payer ?", "answer": "Par MVola.", "order": 2})
        self.client.post("/api/admin/faq/", {"question": "Brouillon", "answer": "x", "is_published": False})
        self.client.post("/api/admin/faq/", {"question": "Comment s'inscrire ?", "answer": "Cliquez sur Inscription.", "order": 1})
        self.assertEqual(a.status_code, 201, a.data)
        self.client.credentials()
        public = self.client.get("/api/public/faq/").data
        self.assertEqual([q["question"] for q in public], ["Comment s'inscrire ?", "Comment payer ?"])
        self.assertNotIn("is_published", public[0])
        self.as_user(self.teacher)
        self.assertEqual(self.client.post("/api/admin/faq/", {"question": "x", "answer": "y"}).status_code, 403)
        self.as_user(self.admin)
        self.assertEqual(self.client.delete(f"/api/admin/faq/{a.data['id']}/").status_code, 400)
        self.assertEqual(self.client.delete(f"/api/admin/faq/{a.data['id']}/?confirm=true").status_code, 204)

    def test_testimonials_stay_hidden_until_published(self):
        self.as_user(self.admin)
        res = self.client.post("/api/admin/testimonials/", {"author_name": "Rina", "author_role": "Freelance", "text": "Très utile."})
        self.assertEqual((res.status_code, res.data["is_published"]), (201, False))
        self.client.credentials()
        self.assertEqual(self.client.get("/api/public/testimonials/").data, [])  # aucun faux témoignage par défaut
        self.as_user(self.admin)
        self.client.patch(f"/api/admin/testimonials/{res.data['id']}/", {"is_published": True})
        self.client.credentials()
        shown = self.client.get("/api/public/testimonials/").data
        self.assertEqual([t["author_name"] for t in shown], ["Rina"])
        self.assertNotIn("course", shown[0])

    def test_contact_form(self):
        payload = {"name": "Visiteur", "email": "v@exemple.com", "subject": "Question", "message": "Bonjour, j'ai une question."}
        res = self.client.post("/api/public/contact/", payload)
        self.assertEqual(res.status_code, 201, res.data)
        message = ContactMessage.objects.get()
        self.assertEqual((message.subject, message.is_handled, message.ip_address), ("Question", False, "127.0.0.1"))
        self.assertTrue(Notification.objects.filter(user=self.admin, title="Nouveau message de contact").exists())
        self.assertEqual(self.client.post("/api/public/contact/", {**payload, "email": "x"}).status_code, 400)
        self.assertEqual(self.client.post("/api/public/contact/", {**payload, "subject": ""}).status_code, 400)
        bot = self.client.post("/api/public/contact/", {**payload, "website": "http://spam.example"})
        self.assertEqual(bot.status_code, 201)
        self.assertEqual(ContactMessage.objects.count(), 1)  # le robot n'enregistre rien

        self.as_user(self.admin)
        listing = self.client.get("/api/admin/contact-messages/?handled=false")
        self.assertEqual(listing.data["count"], 1)
        done = self.client.post(f"/api/admin/contact-messages/{message.pk}/handle/")
        self.assertEqual((done.data["is_handled"], done.data["handled_by"]), (True, self.admin.full_name))
        self.assertEqual(self.client.get("/api/admin/contact-messages/?handled=false").data["count"], 0)
        self.as_user(self.student)
        self.assertEqual(self.client.get("/api/admin/contact-messages/").status_code, 403)

    def test_contact_form_is_rate_limited(self):
        self.client.credentials()
        payload = {"name": "V", "email": "v@exemple.com", "subject": "S", "message": "M"}
        codes = [self.client.post("/api/public/contact/", payload).status_code for _ in range(6)]
        self.assertEqual(codes, [201, 201, 201, 201, 201, 429])


class DashboardTests(LearningBase):
    def test_admin_dashboard(self):
        course = self.build_course()
        pending = self.build_course("En validation", status=CourseStatus.PENDING_REVIEW, category=self.cat2)
        s2 = make_user("s2@e.com")
        Enrollment.objects.create(user=self.student, course=course)
        Enrollment.objects.create(user=s2, course=course)
        CourseCompletion.objects.create(user=self.student, course=course)
        Certificate.objects.create(user=self.student, course=course, student_name="Test User", course_title=course.title, academy_name="A")
        method = PaymentMethod.objects.create(name="MVola")
        Transaction.objects.create(
            user=self.student, course=course, amount=Decimal("5000"), currency="MGA", method=method, method_name="MVola",
            status="CONFIRMED", reference="R1", reviewed_at=timezone.now(),
        )
        Transaction.objects.create(user=s2, course=course, amount=Decimal("5000"), currency="MGA", method=method, method_name="MVola", reference="R2")
        Sanction.objects.create(user=s2, level="TEMPORARY", scope="COURSES", reason="SPAM", ends_at=timezone.now() + timedelta(days=2))
        Sanction.objects.create(user=self.student, level="WARNING", scope="", reason="SPAM")
        ContactMessage.objects.create(name="V", email="v@e.com", subject="S", message="M")
        qz = self.make_quiz(course)
        Attempt.objects.create(user=self.student, assessment=qz.a, status="SUBMITTED", total_points=5)
        self.as_user(self.student)  # génère une connexion récente

        self.as_user(self.admin)
        res = self.client.get("/api/admin/dashboard/")
        self.assertEqual(res.status_code, 200, res.data)
        d = res.data
        self.assertEqual(d["period_days"], 30)
        t = d["totals"]
        self.assertEqual((t["students"], t["trainers"], t["courses"], t["enrollments"]), (2, 2, 2, 2))
        self.assertEqual((t["completed_courses"], t["certificates"], t["transactions"]), (1, 1, 2))
        self.assertEqual(float(t["confirmed_revenue"]["MGA"]), 5000.0)
        self.assertEqual(t["courses_by_status"]["PENDING_REVIEW"], 1)
        self.assertGreaterEqual(t["active_students"], 1)
        p = d["pending"]
        self.assertEqual((p["courses_to_review"], p["payments_to_review"], p["submissions_to_grade"], p["contact_messages"], p["active_restrictions"]), (1, 1, 1, 1, 1))
        self.assertEqual(d["period"]["new_students"], 2)
        self.assertEqual(float(d["period"]["confirmed_revenue"]["MGA"]), 5000.0)
        self.assertEqual(len(d["series"]["registrations"]), 31)
        self.assertEqual(sum(day["count"] for day in d["series"]["registrations"]), 2)
        self.assertEqual(sum(day["count"] for day in d["series"]["enrollments"]), 2)
        self.assertEqual(float(d["series"]["revenue"][0]["amount"]), 5000.0)
        self.assertTrue(d["recent_activity"])
        self.assertEqual(pending.status, "PENDING_REVIEW")

    def test_period_parameter_and_permissions(self):
        self.as_user(self.admin)
        self.assertEqual(len(self.client.get("/api/admin/dashboard/?days=7").data["series"]["registrations"]), 8)
        self.assertEqual(self.client.get("/api/admin/dashboard/?days=9999").data["period_days"], 365)
        self.assertEqual(self.client.get("/api/admin/dashboard/?days=abc").data["period_days"], 30)
        for user in (self.student, self.teacher):
            self.as_user(user)
            self.assertEqual(self.client.get("/api/admin/dashboard/").status_code, 403)
        self.client.credentials()
        self.assertEqual(self.client.get("/api/admin/dashboard/").status_code, 401)
