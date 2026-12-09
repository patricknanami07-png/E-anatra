from accounts.models import Role
from accounts.tests import make_user
from audit.models import AuditLog
from courses.models import Chapter, Lesson, Module
from learning.models import Notification
from learning.tests import LearningBase
from siteconfig.models import SiteSettings

from .models import Certificate, CertificateCriteria, CertificateTemplate, CertificateStatus
from .pdf import render_certificate_pdf


class CertBase(LearningBase):
    def setUp(self):
        super().setUp()
        self.course = self.build_course()
        self.enroll(self.student, self.course)

    def finish(self, user=None, course=None):
        course = course or self.course
        self.as_user(user or self.student)
        for lesson in (course.free_lesson, course.locked_lesson):
            self.client.post(f"/api/learn/lessons/{lesson.pk}/complete/")

    def criteria(self, **extra):
        return CertificateCriteria.objects.create(course=self.course, **extra)


class IssuanceTests(CertBase):
    def test_no_certificate_when_not_configured(self):
        self.finish()
        self.assertFalse(Certificate.objects.exists())
        res = self.client.get(f"/api/certificates/eligibility/{self.course.slug}/")
        self.assertEqual((res.data["available"], res.data["eligible"]), (False, False))
        self.assertEqual(self.client.post(f"/api/certificates/claim/{self.course.slug}/").status_code, 400)

    def test_certificate_is_issued_automatically_when_criteria_are_met(self):
        self.criteria()
        SiteSettings.objects.update_or_create(pk=1, defaults={"academy_name": "Académie Nirina"})
        self.finish()
        cert = Certificate.objects.get()
        self.assertRegex(cert.identifier, r"^AC-[A-Z2-9]{4}-[A-Z2-9]{4}-[A-Z2-9]{4}$")
        self.assertEqual((cert.student_name, cert.course_title, cert.academy_name), ("Test User", self.course.title, "Académie Nirina"))
        self.assertEqual(cert.status, CertificateStatus.VALID)
        self.assertTrue(Notification.objects.filter(user=self.student, title="Certificat délivré !").exists())
        self.assertTrue(AuditLog.objects.filter(action="certificate.issued").exists())
        self.client.post(f"/api/learn/lessons/{self.course.locked_lesson.pk}/complete/")  # idempotent
        self.assertEqual(Certificate.objects.count(), 1)
        mine = self.client.get("/api/certificates/mine/").data
        self.assertEqual((len(mine), mine[0]["identifier"], mine[0]["verify_url"].endswith(f"/verifier/{cert.identifier}")), (1, cert.identifier, True))
        self.assertEqual(self.client.get("/api/me/dashboard/").data["certificates_count"], 1)

    def test_disabled_criteria_issue_nothing(self):
        self.criteria(is_enabled=False)
        self.finish()
        self.assertFalse(Certificate.objects.exists())

    def test_min_average_and_final_exam(self):
        qz = self.make_quiz(self.course, kind="EXAM")
        self.criteria(min_average_percent=80, final_exam=qz.a)
        self.finish()
        self.assertFalse(Certificate.objects.exists())
        checks = {c["code"]: c for c in self.client.get(f"/api/certificates/eligibility/{self.course.slug}/").data["criteria"]}
        self.assertTrue(checks["modules"]["met"])
        self.assertFalse(checks["min_average"]["met"])
        self.assertFalse(checks["final_exam"]["met"])

        self.solve(qz, self.start(qz.a).data["id"], correct=False)          # échec : pas de certificat
        self.assertFalse(Certificate.objects.exists())
        self.solve(qz, self.start(qz.a).data["id"], correct=True)           # réussite : certificat
        cert = Certificate.objects.get()
        self.assertEqual(float(cert.score_percent), 100.0)
        res = self.client.get(f"/api/certificates/eligibility/{self.course.slug}/").data
        self.assertEqual((res["eligible"], res["certificate"]), (True, cert.identifier))

    def test_required_assessments_must_be_passed(self):
        qz = self.make_quiz(self.course, is_required=True)
        self.criteria()
        self.finish()
        self.assertFalse(Certificate.objects.exists())
        self.solve(qz, self.start(qz.a).data["id"])
        self.assertEqual(Certificate.objects.count(), 1)

    def test_required_modules_subset(self):
        second = Module.objects.create(course=self.course, title="Module 2", order=2)
        chapter = Chapter.objects.create(module=second, title="C2", order=1)
        Lesson.objects.create(chapter=chapter, title="Leçon du module 2", order=1)
        criteria = self.criteria()
        self.finish()                                                         # module 1 terminé, module 2 non
        self.assertFalse(Certificate.objects.exists())
        criteria.required_modules.add(self.course.module1)
        res = self.client.post(f"/api/certificates/claim/{self.course.slug}/")
        self.assertEqual(res.status_code, 201, res.data)
        self.assertEqual(self.client.post(f"/api/certificates/claim/{self.course.slug}/").status_code, 200)  # déjà délivré
        self.assertEqual(Certificate.objects.count(), 1)

    def test_claim_reports_missing_criteria(self):
        self.criteria()
        self.as_user(self.student)
        res = self.client.post(f"/api/certificates/claim/{self.course.slug}/")
        self.assertEqual(res.status_code, 400)
        self.assertFalse(next(c for c in res.data["criteria"] if c["code"] == "modules")["met"])

    def test_teachers_do_not_earn_certificates(self):
        self.criteria()
        self.finish(user=self.teacher)
        self.assertFalse(Certificate.objects.exists())


class PdfAndVerificationTests(CertBase):
    def setUp(self):
        super().setUp()
        self.criteria()
        self.finish()
        self.cert = Certificate.objects.get()

    def test_pdf_download_permissions(self):
        url = f"/api/certificates/{self.cert.identifier}/pdf/"
        self.as_user(self.student)
        res = self.client.get(url)
        self.assertEqual(res.status_code, 200)
        self.assertEqual((res["Content-Type"], res.content[:5]), ("application/pdf", b"%PDF-"))
        self.assertIn(self.cert.identifier, res["Content-Disposition"])
        self.as_user(make_user("s2@e.com"))
        self.assertEqual(self.client.get(url).status_code, 403)
        self.as_user(self.admin)
        self.assertEqual(self.client.get(url).status_code, 200)
        self.client.credentials()
        self.assertEqual(self.client.get(url).status_code, 401)
        self.as_user(self.student)
        self.assertEqual(self.client.get("/api/certificates/AC-XXXX-XXXX-XXXX/pdf/").status_code, 404)

    def test_public_verification_exposes_only_what_is_needed(self):
        self.client.credentials()
        res = self.client.get(f"/api/certificates/verify/{self.cert.identifier.lower()}/")
        self.assertEqual(res.status_code, 200)
        self.assertEqual((res.data["valid"], res.data["student_name"], res.data["course_title"]), (True, "Test User", self.course.title))
        self.assertIn("sans accréditation officielle externe", res.data["notice"])
        for private in ("email", "user", "score_percent", "revoke_reason", "template_data"):
            self.assertNotIn(private, res.data)
        missing = self.client.get("/api/certificates/verify/AC-AAAA-BBBB-CCCC/")
        self.assertEqual((missing.status_code, missing.data["valid"]), (404, False))

    def test_revoked_certificate_is_invalid_everywhere(self):
        self.as_user(self.admin)
        cid = self.cert.pk
        self.assertEqual(self.client.post(f"/api/admin/certificates/{cid}/revoke/", {}).status_code, 400)  # motif obligatoire
        res = self.client.post(f"/api/admin/certificates/{cid}/revoke/", {"reason": "Fraude avérée"})
        self.assertEqual((res.status_code, res.data["status"], res.data["revoked_by"]), (200, "REVOKED", self.admin.full_name))
        self.assertEqual(self.client.post(f"/api/admin/certificates/{cid}/revoke/", {"reason": "x"}).status_code, 400)
        self.assertTrue(Notification.objects.filter(user=self.student, title="Certificat révoqué").exists())
        self.assertTrue(AuditLog.objects.filter(action="certificate.revoked").exists())
        self.client.credentials()
        public = self.client.get(f"/api/certificates/verify/{self.cert.identifier}/").data
        self.assertEqual((public["valid"], public["status"]), (False, "REVOKED"))
        self.assertNotIn("revoke_reason", public)
        self.as_user(self.student)
        res = self.client.get(f"/api/certificates/{self.cert.identifier}/pdf/")
        self.assertEqual((res.status_code, res.data["code"]), (403, "revoked"))
        self.as_user(self.admin)
        self.assertEqual(self.client.get(f"/api/certificates/{self.cert.identifier}/pdf/").status_code, 200)
        self.assertEqual(self.client.post(f"/api/admin/certificates/{cid}/reinstate/").data["status"], "VALID")
        self.assertEqual(self.client.post(f"/api/admin/certificates/{cid}/reinstate/").status_code, 400)

    def test_verification_is_rate_limited(self):
        self.client.credentials()
        codes = [self.client.get(f"/api/certificates/verify/AC-AAAA-BBBB-{i:04d}/").status_code for i in range(32)]
        self.assertEqual(codes[0], 404)
        self.assertEqual(codes[-1], 429)

    def test_admin_certificate_list_and_filters(self):
        self.as_user(self.admin)
        res = self.client.get(f"/api/admin/certificates/?q={self.cert.identifier[:7]}")
        self.assertEqual(res.data["count"], 1)
        self.assertEqual((res.data["results"][0]["id"], res.data["results"][0]["user"]["email"]), (self.cert.pk, "s@e.com"))
        self.assertEqual(self.client.get("/api/admin/certificates/?status=REVOKED").data["count"], 0)
        self.assertEqual(self.client.get(f"/api/admin/certificates/?course={self.course.pk}").data["count"], 1)
        self.as_user(self.student)
        self.assertEqual(self.client.get("/api/admin/certificates/").status_code, 403)

    def test_pdf_generator_handles_long_titles_and_unusual_characters(self):
        data = dict(
            academy_name="Académie", title="Certificat", subtitle="Décerné à", student_name="李小龍 Rakoto", course_title="Très " * 40,
            issued_at="01/01/2027", identifier="AC-AAAA-BBBB-CCCC", verify_url="https://exemple.mg/verifier/AC-AAAA-BBBB-CCCC",
            signer_name="", signer_title="", footer="", color="#1d4ed8",
        )
        self.assertEqual(render_certificate_pdf(data)[:5], b"%PDF-")


class AdminConfigTests(CertBase):
    def test_templates_default_and_snapshot(self):
        self.as_user(self.admin)
        first = self.client.post("/api/admin/certificate-templates/", {"name": "Classique", "title": "Attestation de réussite", "signer_name": "La Direction", "primary_color": "#112233", "is_default": True})
        self.assertEqual(first.status_code, 201, first.data)
        second = self.client.post("/api/admin/certificate-templates/", {"name": "Moderne", "is_default": True})
        self.assertEqual(second.status_code, 201)
        self.assertEqual(list(CertificateTemplate.objects.filter(is_default=True).values_list("name", flat=True)), ["Moderne"])
        self.assertEqual(self.client.post("/api/admin/certificate-templates/", {"name": "X", "primary_color": "rouge"}).status_code, 400)

        self.client.patch(f"/api/admin/certificate-templates/{second.data['id']}/", {"is_default": False})
        self.client.patch(f"/api/admin/certificate-templates/{first.data['id']}/", {"is_default": True})
        self.criteria()
        self.finish()
        cert = Certificate.objects.get()
        self.assertEqual((cert.template_data["title"], cert.template_data["color"]), ("Attestation de réussite", "#112233"))
        self.as_user(self.admin)
        self.client.patch(f"/api/admin/certificate-templates/{first.data['id']}/", {"title": "Titre modifié"})
        cert.refresh_from_db()
        self.assertEqual(cert.template_data["title"], "Attestation de réussite")  # un certificat déjà délivré ne change pas
        self.assertEqual(self.client.delete(f"/api/admin/certificate-templates/{first.data['id']}/").status_code, 400)
        self.assertEqual(self.client.delete(f"/api/admin/certificate-templates/{first.data['id']}/?confirm=true").status_code, 204)

    def test_templates_are_admin_only(self):
        for user in (self.student, self.teacher):
            self.as_user(user)
            self.assertEqual(self.client.get("/api/admin/certificate-templates/").status_code, 403)
            self.assertEqual(self.client.post("/api/admin/certificate-criteria/", {"course": self.course.pk}).status_code, 403)

    def test_criteria_validation(self):
        other = self.build_course("Autre cours", category=self.cat2)
        quiz, exam = self.make_quiz(self.course), self.make_quiz(self.course, kind="EXAM")
        foreign_exam = self.make_quiz(other, kind="EXAM")
        self.as_user(self.admin)
        post = lambda **kw: self.client.post("/api/admin/certificate-criteria/", {"course": self.course.pk, **kw})
        self.assertEqual(post(required_modules=[other.module1.pk]).status_code, 400)
        self.assertEqual(post(final_exam=quiz.a.pk).status_code, 400)          # pas un examen
        self.assertEqual(post(final_exam=foreign_exam.a.pk).status_code, 400)  # autre formation
        self.assertEqual(post(min_average_percent=101).status_code, 400)
        ok = post(min_average_percent=70, final_exam=exam.a.pk, required_modules=[self.course.module1.pk])
        self.assertEqual(ok.status_code, 201, ok.data)
        self.assertEqual(post().status_code, 400)                                # un seul jeu de critères par formation
        cid = ok.data["id"]
        self.assertEqual(self.client.patch(f"/api/admin/certificate-criteria/{cid}/", {"course": other.pk}).status_code, 400)
        self.assertEqual(self.client.get(f"/api/admin/certificate-criteria/?course={self.course.pk}").data[0]["id"], cid)
        self.assertEqual(self.client.delete(f"/api/admin/certificate-criteria/{cid}/").status_code, 400)
        self.assertEqual(self.client.delete(f"/api/admin/certificate-criteria/{cid}/?confirm=true").status_code, 204)

    def test_bulk_issue_for_students_who_already_qualify(self):
        s2 = make_user("s2@e.com")
        self.enroll(s2, self.course)
        self.finish()
        self.finish(user=s2)
        self.assertFalse(Certificate.objects.exists())
        criteria = self.criteria()
        self.as_user(self.admin)
        res = self.client.post(f"/api/admin/certificate-criteria/{criteria.pk}/issue-eligible/")
        self.assertEqual(res.data["issued"], 2)
        self.assertEqual(self.client.post(f"/api/admin/certificate-criteria/{criteria.pk}/issue-eligible/").data["issued"], 0)
        self.assertEqual(Certificate.objects.count(), 2)
        self.assertEqual(Role.ETUDIANT, self.student.role)
