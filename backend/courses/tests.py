import shutil
import tempfile
from datetime import timedelta

from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import override_settings
from django.utils import timezone

from accounts.models import Role
from accounts.tests import BaseTest, make_user
from audit.models import AuditLog

from .models import (
    Category, Chapter, Course, CourseAccessGrant, CourseStatus, Enrollment, Lesson, LessonResource, Module, School,
)

PDF = b"%PDF-1.4\n%contenu de test\n"


class CourseBase(BaseTest):
    def setUp(self):
        super().setUp()
        self.school = School.objects.create(name="Freelance", slug="freelance", disclaimer="Avertissement test")
        self.cat = Category.objects.create(school=self.school, name="Fiverr", slug="fiverr")
        self.cat2 = Category.objects.create(school=self.school, name="Upwork", slug="upwork")
        self.admin = make_user("admin@e.com", Role.ADMIN)
        self.teacher = make_user("t@e.com", Role.FORMATEUR)
        self.other_teacher = make_user("t2@e.com", Role.FORMATEUR)
        self.student = make_user("s@e.com")

    def build_course(self, title="Fiverr pour debutants", instructor=None, status=CourseStatus.PUBLISHED, **kw):
        course = Course.objects.create(
            category=kw.pop("category", self.cat), instructor=instructor or self.teacher, title=title,
            slug=title.lower().replace(" ", "-"), status=status, summary="Résumé " + title,
            published_at=timezone.now() if status == CourseStatus.PUBLISHED else None, **kw,
        )
        module = Module.objects.create(course=course, title="Module 1", order=1)
        chapter = Chapter.objects.create(module=module, title="Chapitre 1", order=1)
        free = Lesson.objects.create(chapter=chapter, title="Leçon gratuite", is_free=True, content="Contenu libre", order=1)
        locked = Lesson.objects.create(chapter=chapter, title="Leçon verrouillée", content="Contenu protégé", order=2)
        course.free_lesson, course.locked_lesson, course.module1 = free, locked, module
        return course

    def as_user(self, user):
        self.client.credentials()
        return self.auth_as(user)


class CatalogTests(CourseBase):
    def test_catalog_lists_only_published(self):
        self.build_course("Publiée")
        self.build_course("Brouillon", status=CourseStatus.DRAFT)
        res = self.client.get("/api/catalog/courses/")
        self.assertEqual(res.status_code, 200)
        self.assertEqual([c["title"] for c in res.data["results"]], ["Publiée"])
        self.assertEqual(res.data["results"][0]["lessons_count"], 2)

    def test_catalog_filters_and_search(self):
        self.build_course("Fiverr debutant", level="DEBUTANT")
        self.build_course("Upwork avance", level="AVANCE", is_premium=True, price=50000, category=self.cat2)
        get = lambda qs: [c["title"] for c in self.client.get("/api/catalog/courses/?" + qs).data["results"]]
        self.assertEqual(get("level=AVANCE"), ["Upwork avance"])
        self.assertEqual(get("access=premium"), ["Upwork avance"])
        self.assertEqual(get("access=free"), ["Fiverr debutant"])
        self.assertEqual(get("category=upwork"), ["Upwork avance"])
        self.assertEqual(get("school=freelance&q=fiverr"), ["Fiverr debutant"])
        self.assertEqual(get("price_min=10000"), ["Upwork avance"])
        self.assertEqual(get("price_max=10"), ["Fiverr debutant"])
        self.assertEqual(get("school=inconnue"), [])

    def test_detail_exposes_structure_without_content(self):
        course = self.build_course()
        res = self.client.get(f"/api/catalog/courses/{course.slug}/")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["disclaimer"], "Avertissement test")
        lessons = res.data["modules"][0]["chapters"][0]["lessons"]
        self.assertEqual([l["accessible"] for l in lessons], [True, False])
        self.assertNotIn("content", lessons[0])
        self.assertFalse(res.data["has_full_access"])

    def test_draft_course_is_not_public(self):
        course = self.build_course(status=CourseStatus.DRAFT)
        self.assertEqual(self.client.get(f"/api/catalog/courses/{course.slug}/").status_code, 404)

    def test_schools_endpoint_has_disclaimer_and_counts(self):
        self.build_course()
        res = self.client.get("/api/catalog/schools/")
        self.assertEqual(res.status_code, 200)
        school = res.data[0]
        self.assertEqual(school["disclaimer"], "Avertissement test")
        self.assertEqual({c["slug"]: c["courses_count"] for c in school["categories"]}, {"fiverr": 1, "upwork": 0})

    def test_instructors_listed_only_with_published_course(self):
        self.build_course()
        self.build_course("Autre", instructor=self.other_teacher, status=CourseStatus.DRAFT)
        res = self.client.get("/api/catalog/instructors/")
        self.assertEqual([i["id"] for i in res.data], [self.teacher.pk])

    def test_seed_schools_is_idempotent(self):
        call_command("seed_schools", verbosity=0)
        count = Category.objects.count()
        call_command("seed_schools", verbosity=0)
        self.assertEqual(Category.objects.count(), count)
        self.assertEqual(School.objects.filter(slug__startswith="ecole").count(), 5)
        self.assertTrue(School.objects.get(slug__contains="trading").disclaimer)


class StudioTests(CourseBase):
    payload = {"title": "Ma formation", "category": None, "summary": "Résumé", "level": "DEBUTANT"}

    def create_as_teacher(self, **extra):
        self.as_user(self.teacher)
        return self.client.post("/api/studio/courses/", {**self.payload, "category": self.cat.pk, **extra})

    def test_teacher_creates_draft_with_forced_fields(self):
        res = self.create_as_teacher(is_premium=True, price="9999", status="PUBLISHED", instructor=self.other_teacher.pk)
        self.assertEqual(res.status_code, 201, res.data)
        course = Course.objects.get(pk=res.data["id"])
        self.assertEqual(course.status, CourseStatus.DRAFT)
        self.assertEqual(course.instructor, self.teacher)
        self.assertFalse(course.is_premium)
        self.assertEqual(course.price, 0)
        self.assertEqual(course.slug, "ma-formation")

    def test_slug_is_unique(self):
        self.create_as_teacher()
        res = self.create_as_teacher()
        self.assertEqual(res.data["slug"], "ma-formation-2")

    def test_student_cannot_use_studio(self):
        self.as_user(self.student)
        self.assertEqual(self.client.get("/api/studio/courses/").status_code, 403)
        self.assertEqual(self.client.post("/api/studio/courses/", {**self.payload, "category": self.cat.pk}).status_code, 403)

    def test_teacher_only_sees_and_edits_own_courses(self):
        mine = self.build_course("Mienne")
        theirs = self.build_course("Autre", instructor=self.other_teacher)
        self.as_user(self.teacher)
        ids = [c["id"] for c in self.client.get("/api/studio/courses/").data["results"]]
        self.assertEqual(ids, [mine.pk])
        self.assertEqual(self.client.get(f"/api/studio/courses/{theirs.pk}/").status_code, 404)
        self.assertEqual(self.client.patch(f"/api/studio/courses/{theirs.pk}/", {"title": "Piraté"}).status_code, 404)

    def test_teacher_cannot_add_content_to_foreign_course(self):
        theirs = self.build_course("Autre", instructor=self.other_teacher)
        self.as_user(self.teacher)
        res = self.client.post("/api/studio/modules/", {"course": theirs.pk, "title": "Intrus"})
        self.assertEqual(res.status_code, 400)
        self.assertEqual(self.client.delete(f"/api/studio/modules/{theirs.module1.pk}/").status_code, 404)

    def test_teacher_builds_structure(self):
        course = self.create_as_teacher().data
        mod = self.client.post("/api/studio/modules/", {"course": course["id"], "title": "M1", "order": 1})
        self.assertEqual(mod.status_code, 201, mod.data)
        chap = self.client.post("/api/studio/chapters/", {"module": mod.data["id"], "title": "C1"})
        self.assertEqual(chap.status_code, 201, chap.data)
        les = self.client.post("/api/studio/lessons/", {"chapter": chap.data["id"], "title": "L1", "content": "Texte"})
        self.assertEqual(les.status_code, 201, les.data)
        detail = self.client.get(f"/api/studio/courses/{course['id']}/")
        self.assertEqual(detail.data["modules"][0]["chapters"][0]["lessons"][0]["title"], "L1")

    def test_free_and_pricing_flags_are_admin_only(self):
        course = self.build_course(status=CourseStatus.DRAFT)
        self.as_user(self.teacher)
        self.client.patch(f"/api/studio/courses/{course.pk}/", {"is_premium": True, "price": "5000"})
        self.client.patch(f"/api/studio/lessons/{course.locked_lesson.pk}/", {"is_free": True})
        self.client.patch(f"/api/studio/modules/{course.module1.pk}/", {"is_free_preview": True})
        course.refresh_from_db(); course.locked_lesson.refresh_from_db(); course.module1.refresh_from_db()
        self.assertFalse(course.is_premium)
        self.assertFalse(course.locked_lesson.is_free)
        self.assertFalse(course.module1.is_free_preview)

        self.as_user(self.admin)
        res = self.client.patch(f"/api/studio/courses/{course.pk}/", {"is_premium": True, "price": "5000"})
        self.assertEqual(res.status_code, 200, res.data)
        self.client.patch(f"/api/studio/lessons/{course.locked_lesson.pk}/", {"is_free": True})
        course.refresh_from_db(); course.locked_lesson.refresh_from_db()
        self.assertTrue(course.is_premium)
        self.assertEqual(int(course.price), 5000)
        self.assertTrue(course.locked_lesson.is_free)

    def test_submit_requires_content(self):
        course = self.create_as_teacher().data
        res = self.client.post(f"/api/studio/courses/{course['id']}/submit/")
        self.assertEqual(res.status_code, 400)

    def test_review_flow(self):
        course = self.build_course(status=CourseStatus.DRAFT)
        self.as_user(self.teacher)
        self.assertEqual(self.client.post(f"/api/studio/courses/{course.pk}/submit/").status_code, 200)
        course.refresh_from_db()
        self.assertEqual(course.status, CourseStatus.PENDING_REVIEW)
        # verrouillée pendant la validation
        self.assertEqual(self.client.patch(f"/api/studio/courses/{course.pk}/", {"title": "Changé"}).status_code, 403)
        self.assertEqual(self.client.post("/api/studio/modules/", {"course": course.pk, "title": "X"}).status_code, 403)
        # le formateur ne peut pas publier
        self.assertEqual(self.client.post(f"/api/studio/courses/{course.pk}/publish/").status_code, 403)
        self.assertEqual(self.client.get("/api/catalog/courses/").data["count"], 0)

        self.as_user(self.admin)
        self.assertEqual(self.client.post(f"/api/studio/courses/{course.pk}/reject/").status_code, 400)
        self.assertEqual(self.client.post(f"/api/studio/courses/{course.pk}/reject/", {"note": "Trop court"}).status_code, 200)
        course.refresh_from_db()
        self.assertEqual((course.status, course.review_note), (CourseStatus.REJECTED, "Trop court"))

        self.as_user(self.teacher)
        self.assertEqual(self.client.post(f"/api/studio/courses/{course.pk}/submit/").status_code, 200)
        self.as_user(self.admin)
        self.assertEqual(self.client.post(f"/api/studio/courses/{course.pk}/publish/").status_code, 200)
        self.client.credentials()
        self.assertEqual(self.client.get("/api/catalog/courses/").data["count"], 1)
        self.as_user(self.admin)
        self.assertEqual(self.client.post(f"/api/studio/courses/{course.pk}/unpublish/").status_code, 200)
        self.client.credentials()
        self.assertEqual(self.client.get("/api/catalog/courses/").data["count"], 0)
        actions = set(AuditLog.objects.values_list("action", flat=True))
        self.assertTrue({"course.submitted", "course.rejected", "course.published", "course.unpublished"} <= actions)

    def test_delete_rules(self):
        draft = self.build_course("Brouillon", status=CourseStatus.DRAFT)
        published = self.build_course("Publiée")
        self.as_user(self.teacher)
        self.assertEqual(self.client.delete(f"/api/studio/courses/{draft.pk}/").status_code, 400)  # confirmation
        self.assertEqual(self.client.delete(f"/api/studio/courses/{published.pk}/?confirm=true").status_code, 400)
        self.assertEqual(self.client.delete(f"/api/studio/courses/{draft.pk}/?confirm=true").status_code, 204)
        Enrollment.objects.create(user=self.student, course=published)
        self.as_user(self.admin)
        self.assertEqual(self.client.delete(f"/api/studio/courses/{published.pk}/?confirm=true").status_code, 400)

    def test_admin_manages_schools_and_categories(self):
        self.as_user(self.admin)
        res = self.client.post("/api/admin/schools/", {"name": "École de Test", "description": "d"})
        self.assertEqual(res.status_code, 201, res.data)
        self.assertEqual(res.data["slug"], "ecole-de-test")
        cat = self.client.post("/api/admin/categories/", {"school": res.data["id"], "name": "Cat 1"})
        self.assertEqual(cat.status_code, 201, cat.data)
        self.assertEqual(self.client.delete(f"/api/admin/schools/{res.data['id']}/").status_code, 400)  # confirmation
        self.assertEqual(self.client.delete(f"/api/admin/schools/{res.data['id']}/?confirm=true").status_code, 204)
        # une école qui contient des formations ne peut pas être supprimée
        self.build_course()
        self.assertEqual(self.client.delete(f"/api/admin/schools/{self.school.pk}/?confirm=true").status_code, 400)
        self.assertEqual(self.client.delete(f"/api/admin/categories/{self.cat.pk}/?confirm=true").status_code, 400)

    def test_teacher_cannot_manage_schools(self):
        self.as_user(self.teacher)
        self.assertEqual(self.client.post("/api/admin/schools/", {"name": "Pirate"}).status_code, 403)


class AccessTests(CourseBase):
    def test_enroll_free_course_and_list(self):
        course = self.build_course()
        self.as_user(self.student)
        self.assertEqual(self.client.post(f"/api/catalog/courses/{course.slug}/enroll/").status_code, 201)
        self.assertEqual(self.client.post(f"/api/catalog/courses/{course.slug}/enroll/").status_code, 200)
        mine = self.client.get("/api/me/enrollments/")
        self.assertEqual([c["id"] for c in mine.data["results"]], [course.pk])
        self.assertTrue(self.client.get(f"/api/catalog/courses/{course.slug}/").data["is_enrolled"])

    def test_enroll_requires_login(self):
        course = self.build_course()
        self.assertEqual(self.client.post(f"/api/catalog/courses/{course.slug}/enroll/").status_code, 401)

    def test_premium_enrollment_requires_grant(self):
        course = self.build_course(is_premium=True, price=10000)
        self.as_user(self.student)
        res = self.client.post(f"/api/catalog/courses/{course.slug}/enroll/")
        self.assertEqual(res.status_code, 403)
        self.assertEqual(res.data["code"], "premium_required")
        self.assertFalse(Enrollment.objects.filter(user=self.student).exists())

        self.as_user(self.admin)
        grant = self.client.post("/api/admin/access-grants/", {"user": self.student.pk, "course": course.pk, "reason": "Bourse"})
        self.assertEqual(grant.status_code, 201, grant.data)
        self.assertTrue(Enrollment.objects.filter(user=self.student, course=course).exists())

        self.as_user(self.student)
        self.assertEqual(self.client.get(f"/api/learn/lessons/{course.locked_lesson.pk}/").status_code, 200)
        self.assertTrue(self.client.get(f"/api/catalog/courses/{course.slug}/").data["has_full_access"])

        self.as_user(self.admin)
        self.client.post(f"/api/admin/access-grants/{grant.data['id']}/revoke/")
        self.as_user(self.student)
        res = self.client.get(f"/api/learn/lessons/{course.locked_lesson.pk}/")
        self.assertEqual((res.status_code, res.data["code"]), (403, "premium_required"))

    def test_expired_grant_gives_no_access(self):
        course = self.build_course(is_premium=True)
        CourseAccessGrant.objects.create(user=self.student, course=course, expires_at=timezone.now() - timedelta(days=1))
        Enrollment.objects.create(user=self.student, course=course)
        self.as_user(self.student)
        self.assertEqual(self.client.get(f"/api/learn/lessons/{course.locked_lesson.pk}/").status_code, 403)

    def test_grant_expiry_must_be_in_future(self):
        course = self.build_course(is_premium=True)
        self.as_user(self.admin)
        past = (timezone.now() - timedelta(days=1)).isoformat()
        res = self.client.post("/api/admin/access-grants/", {"user": self.student.pk, "course": course.pk, "expires_at": past})
        self.assertEqual(res.status_code, 400)

    def test_lesson_access_rules_on_free_course(self):
        course = self.build_course()
        self.assertEqual(self.client.get(f"/api/learn/lessons/{course.free_lesson.pk}/").status_code, 401)
        self.as_user(self.student)
        free = self.client.get(f"/api/learn/lessons/{course.free_lesson.pk}/")
        self.assertEqual((free.status_code, free.data["content"]), (200, "Contenu libre"))
        locked = self.client.get(f"/api/learn/lessons/{course.locked_lesson.pk}/")
        self.assertEqual((locked.status_code, locked.data["code"]), (403, "enrollment_required"))
        self.client.post(f"/api/catalog/courses/{course.slug}/enroll/")
        self.assertEqual(self.client.get(f"/api/learn/lessons/{course.locked_lesson.pk}/").data["content"], "Contenu protégé")

    def test_free_module_preview_opens_all_its_lessons(self):
        course = self.build_course(is_premium=True)
        course.module1.is_free_preview = True
        course.module1.save()
        self.as_user(self.student)
        self.assertEqual(self.client.get(f"/api/learn/lessons/{course.locked_lesson.pk}/").status_code, 200)

    def test_unpublished_course_blocks_students_but_not_owner(self):
        course = self.build_course(status=CourseStatus.UNPUBLISHED)
        Enrollment.objects.create(user=self.student, course=course)
        self.as_user(self.student)
        self.assertEqual(self.client.get(f"/api/learn/lessons/{course.free_lesson.pk}/").status_code, 403)
        self.as_user(self.teacher)
        self.assertEqual(self.client.get(f"/api/learn/lessons/{course.locked_lesson.pk}/").status_code, 200)
        self.as_user(self.other_teacher)
        self.assertEqual(self.client.get(f"/api/learn/lessons/{course.locked_lesson.pk}/").status_code, 403)

    def test_favorites(self):
        course = self.build_course()
        self.as_user(self.student)
        self.assertEqual(self.client.post(f"/api/catalog/courses/{course.slug}/favorite/").status_code, 201)
        self.assertEqual([c["id"] for c in self.client.get("/api/me/favorites/").data["results"]], [course.pk])
        self.assertTrue(self.client.get("/api/catalog/courses/").data["results"][0]["is_favorite"])
        self.assertEqual(self.client.delete(f"/api/catalog/courses/{course.slug}/favorite/").status_code, 204)
        self.assertEqual(self.client.get("/api/me/favorites/").data["count"], 0)


class FileTests(CourseBase):
    def setUp(self):
        super().setUp()
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.settings_override = override_settings(PRIVATE_MEDIA_ROOT=self.tmp)
        self.settings_override.enable()
        self.addCleanup(self.settings_override.disable)
        self.course = self.build_course()

    def upload(self, lesson=None, name="support.pdf", content=PDF, kind="PDF", **extra):
        lesson = lesson or self.course.locked_lesson
        return self.client.post(
            "/api/studio/resources/",
            {"lesson": lesson.pk, "kind": kind, "title": "Support", "file": SimpleUploadedFile(name, content), **extra},
            format="multipart",
        )

    def test_valid_upload_and_signed_download(self):
        self.as_user(self.teacher)
        res = self.upload()
        self.assertEqual(res.status_code, 201, res.data)
        self.assertNotIn("file", res.data)
        self.assertEqual((res.data["original_name"], res.data["size_bytes"]), ("support.pdf", len(PDF)))
        self.assertTrue(res.data["is_downloadable"])
        rid = res.data["id"]

        # le fichier est bien hors de MEDIA_ROOT, dans le stockage privé
        self.assertTrue(LessonResource.objects.get(pk=rid).file.path.startswith(self.tmp))

        self.as_user(self.student)
        denied = self.client.get(f"/api/learn/resources/{rid}/link/")
        self.assertEqual(denied.status_code, 403)
        self.client.post(f"/api/catalog/courses/{self.course.slug}/enroll/")
        link = self.client.get(f"/api/learn/resources/{rid}/link/")
        self.assertEqual(link.status_code, 200)

        self.client.credentials()  # le lien signé fonctionne sans en-tête d'authentification
        file_res = self.client.get(link.data["url"])
        self.assertEqual(file_res.status_code, 200)
        self.assertEqual(b"".join(file_res.streaming_content), PDF)
        self.assertEqual(file_res["Content-Type"], "application/pdf")
        self.assertIn("inline", file_res["Content-Disposition"])
        file_res.close()

    def test_upload_validation(self):
        self.as_user(self.teacher)
        self.assertEqual(self.upload(content=b"ceci n'est pas un pdf").status_code, 400)       # signature
        self.assertEqual(self.upload(name="virus.exe").status_code, 400)                         # extension
        self.assertEqual(self.upload(name="a.mp4", kind="VIDEO", content=b"x" * 40).status_code, 400)
        self.assertEqual(self.upload(name="a.png", kind="IMAGE", content=b"pas une image").status_code, 400)
        mp4 = b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 20
        self.assertEqual(self.upload(name="cours.mp4", kind="VIDEO", content=mp4).status_code, 201)
        self.assertEqual(self.upload(name="data.xlsx", kind="DOCUMENT", content=b"PK\x03\x04" + b"\x00" * 20).status_code, 201)
        self.assertEqual(LessonResource.objects.count(), 2)

    def test_upload_needs_file_and_ownership(self):
        self.as_user(self.teacher)
        res = self.client.post("/api/studio/resources/", {"lesson": self.course.locked_lesson.pk, "kind": "PDF", "title": "x"}, format="multipart")
        self.assertEqual(res.status_code, 400)
        self.as_user(self.other_teacher)
        self.assertEqual(self.upload().status_code, 400)
        self.as_user(self.student)
        self.assertEqual(self.upload().status_code, 403)

    def test_link_is_rejected_when_tampered_expired_or_user_loses_access(self):
        self.as_user(self.teacher)
        rid = self.upload().data["id"]
        Enrollment.objects.create(user=self.student, course=self.course)
        self.as_user(self.student)
        url = self.client.get(f"/api/learn/resources/{rid}/link/").data["url"]
        self.client.credentials()
        self.assertEqual(self.client.get(url[:-3] + "xyz/").status_code, 403)
        self.assertEqual(self.client.get("/api/files/n-importe-quoi/").status_code, 403)
        with override_settings(FILE_LINK_MAX_AGE=-1):
            self.assertEqual(self.client.get(url).status_code, 403)
        # compte désactivé → plus d'accès, même avec un lien encore valide
        self.student.is_active = False
        self.student.save()
        self.assertEqual(self.client.get(url).status_code, 403)
        # inscription retirée → plus d'accès
        self.student.is_active = True
        self.student.save()
        Enrollment.objects.filter(user=self.student).delete()
        self.assertEqual(self.client.get(url).status_code, 403)

    def test_video_style_range_requests(self):
        self.as_user(self.teacher)
        rid = self.upload().data["id"]
        link = self.client.get(f"/api/learn/resources/{rid}/link/").data["url"]
        self.client.credentials()
        part = self.client.get(link, HTTP_RANGE="bytes=0-3")
        self.assertEqual((part.status_code, b"".join(part.streaming_content)), (206, PDF[:4]))
        self.assertEqual(part["Content-Range"], f"bytes 0-3/{len(PDF)}")
        part.close()
        tail = self.client.get(link, HTTP_RANGE="bytes=-4")
        self.assertEqual(b"".join(tail.streaming_content), PDF[-4:])
        tail.close()
        self.assertEqual(self.client.get(link, HTTP_RANGE="bytes=9999-").status_code, 416)
        full = self.client.get(link)
        self.assertEqual((full.status_code, full["Accept-Ranges"]), (200, "bytes"))
        full.close()

    def test_deleting_resource_removes_file(self):
        self.as_user(self.teacher)
        rid = self.upload().data["id"]
        path = LessonResource.objects.get(pk=rid).file.path
        import os
        self.assertTrue(os.path.exists(path))
        self.assertEqual(self.client.delete(f"/api/studio/resources/{rid}/").status_code, 204)
        self.assertFalse(os.path.exists(path))

    def test_x_accel_redirect_mode(self):
        self.as_user(self.teacher)
        rid = self.upload().data["id"]
        link = self.client.get(f"/api/learn/resources/{rid}/link/").data["url"]
        self.client.credentials()
        with override_settings(USE_X_ACCEL=True):
            res = self.client.get(link)
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res["X-Accel-Redirect"].startswith("/protected/resources/"))
