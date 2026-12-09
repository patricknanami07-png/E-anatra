import shutil
import tempfile
from pathlib import Path
from datetime import timedelta
from types import SimpleNamespace

from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import override_settings
from django.utils import timezone

from accounts.tests import make_user
from courses.models import Course, CourseStatus, Enrollment
from courses.tests import CourseBase

from . import services
from .models import (
    Assessment, Attempt, AttemptStatus, Badge, Choice, CourseCompletion, LessonProgress,
    Notification, Question, UserBadge, UserStats, XPEvent,
)

PDF = b"%PDF-1.4\n%devoir\n"


class LearningBase(CourseBase):
    def setUp(self):
        super().setUp()
        self._tokens = {}
        call_command("seed_badges", verbosity=0)

    def as_user(self, user):
        self.client.credentials()
        if user.pk not in self._tokens:
            self._tokens[user.pk] = self.auth_as(user)["access"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {self._tokens[user.pk]}")

    def enroll(self, user, course):
        Enrollment.objects.create(user=user, course=course)

    def make_quiz(self, course, kind="QUIZ", published=True, **kw):
        a = Assessment.objects.create(course=course, title="Quiz", kind=kind, is_published=published, pass_score=60, **kw)
        q1 = Question.objects.create(assessment=a, kind="SINGLE", prompt="2+2 ?", points=2, order=1, explanation="Parce que 4.")
        ok1 = Choice.objects.create(question=q1, text="4", is_correct=True)
        bad1 = Choice.objects.create(question=q1, text="5")
        q2 = Question.objects.create(assessment=a, kind="MULTIPLE", prompt="Nombres pairs", points=2, order=2)
        ok2a = Choice.objects.create(question=q2, text="2", is_correct=True)
        ok2b = Choice.objects.create(question=q2, text="4", is_correct=True)
        bad2 = Choice.objects.create(question=q2, text="3")
        q3 = Question.objects.create(assessment=a, kind="TEXT", prompt="Capitale de la France ?", points=1, order=3, accepted_answers=["Paris"])
        return SimpleNamespace(a=a, q1=q1, q2=q2, q3=q3, ok1=ok1, bad1=bad1, ok2a=ok2a, ok2b=ok2b, bad2=bad2)

    def answers(self, attempt_id, items):
        return self.client.put(f"/api/learn/attempts/{attempt_id}/answers/", {"answers": items})

    def solve(self, qz, attempt_id, correct=True):
        if correct:
            items = [
                {"question": qz.q1.pk, "choices": [qz.ok1.pk]},
                {"question": qz.q2.pk, "choices": [qz.ok2a.pk, qz.ok2b.pk]},
                {"question": qz.q3.pk, "text": "  paris "},
            ]
        else:
            items = [{"question": qz.q1.pk, "choices": [qz.bad1.pk]}, {"question": qz.q3.pk, "text": "Lyon"}]
        self.assertEqual(self.answers(attempt_id, items).status_code, 200)
        return self.client.post(f"/api/learn/attempts/{attempt_id}/submit/")

    def start(self, assessment):
        return self.client.post(f"/api/learn/assessments/{assessment.pk}/start/")

    def xp(self, user):
        return UserStats.objects.get(user=user).total_xp


# ================================================================ Progression
class ProgressTests(LearningBase):
    def test_complete_lesson_awards_xp_once_and_badge(self):
        course = self.build_course()
        self.enroll(self.student, course)
        self.as_user(self.student)
        url = f"/api/learn/lessons/{course.locked_lesson.pk}/complete/"
        res = self.client.post(url)
        self.assertEqual(res.status_code, 200, res.data)
        self.assertTrue(res.data["completed"])
        self.assertEqual(res.data["course_percent"], 50)
        xp_after_first = self.xp(self.student)
        self.assertGreaterEqual(xp_after_first, 10)
        self.assertTrue(UserBadge.objects.filter(user=self.student, badge__code="FIRST_LESSON").exists())
        self.client.post(url)
        self.assertEqual(self.xp(self.student), xp_after_first)
        res = self.client.delete(url)
        self.assertFalse(res.data["completed"])
        self.client.post(url)
        self.assertEqual(self.xp(self.student), xp_after_first)  # aucune XP en double

    def test_complete_requires_access(self):
        course = self.build_course()
        self.as_user(self.student)
        res = self.client.post(f"/api/learn/lessons/{course.locked_lesson.pk}/complete/")
        self.assertEqual((res.status_code, res.data["code"]), (403, "enrollment_required"))
        self.assertEqual(self.client.post(f"/api/learn/lessons/{course.free_lesson.pk}/complete/").status_code, 200)
        self.client.credentials()
        self.assertEqual(self.client.post(f"/api/learn/lessons/{course.free_lesson.pk}/complete/").status_code, 401)

    def test_course_progress_and_next_lesson(self):
        course = self.build_course()
        self.enroll(self.student, course)
        self.as_user(self.student)
        self.client.post(f"/api/learn/lessons/{course.free_lesson.pk}/complete/")
        res = self.client.get(f"/api/learn/courses/{course.slug}/progress/")
        self.assertEqual(res.status_code, 200)
        self.assertEqual((res.data["percent"], res.data["completed_lessons"], res.data["total_lessons"]), (50, 1, 2))
        self.assertEqual(res.data["next_lesson_id"], course.locked_lesson.pk)
        self.assertEqual(res.data["completed_lesson_ids"], [course.free_lesson.pk])
        self.assertFalse(res.data["completed"])
        self.assertEqual(res.data["modules"][0]["completed_lessons"], 1)

    def test_course_completion_gives_xp_badge_and_notification(self):
        course = self.build_course()
        self.enroll(self.student, course)
        self.as_user(self.student)
        for lesson in (course.free_lesson, course.locked_lesson):
            self.client.post(f"/api/learn/lessons/{lesson.pk}/complete/")
        self.assertTrue(CourseCompletion.objects.filter(user=self.student, course=course).exists())
        self.assertTrue(XPEvent.objects.filter(user=self.student, reason="COURSE").exists())
        self.assertTrue(UserBadge.objects.filter(user=self.student, badge__code="FIRST_COURSE").exists())
        self.assertTrue(Notification.objects.filter(user=self.student, title="Formation terminée !").exists())
        self.assertTrue(self.client.get(f"/api/learn/courses/{course.slug}/progress/").data["completed"])

    def test_required_assessment_blocks_completion_until_passed(self):
        course = self.build_course()
        qz = self.make_quiz(course, is_required=True)
        self.enroll(self.student, course)
        self.as_user(self.student)
        for lesson in (course.free_lesson, course.locked_lesson):
            self.client.post(f"/api/learn/lessons/{lesson.pk}/complete/")
        progress = self.client.get(f"/api/learn/courses/{course.slug}/progress/").data
        self.assertFalse(progress["completed"])
        self.assertEqual(progress["required_assessments_pending"], 1)
        self.assertFalse(CourseCompletion.objects.exists())
        attempt = self.start(qz.a).data
        self.solve(qz, attempt["id"])
        self.assertTrue(CourseCompletion.objects.filter(user=self.student, course=course).exists())

    def test_viewing_a_lesson_records_last_viewed_for_students_only(self):
        course = self.build_course()
        self.enroll(self.student, course)
        self.as_user(self.student)
        self.client.get(f"/api/learn/lessons/{course.locked_lesson.pk}/")
        progress = LessonProgress.objects.get(user=self.student, lesson=course.locked_lesson)
        self.assertIsNone(progress.completed_at)
        self.as_user(self.teacher)
        self.client.get(f"/api/learn/lessons/{course.locked_lesson.pk}/")
        self.assertFalse(LessonProgress.objects.filter(user=self.teacher).exists())

    def test_staff_and_non_students_get_no_xp(self):
        course = self.build_course()
        self.as_user(self.teacher)
        self.client.post(f"/api/learn/lessons/{course.free_lesson.pk}/complete/")
        self.assertFalse(XPEvent.objects.filter(user=self.teacher).exists())
        self.as_user(self.other_teacher)
        self.client.post(f"/api/learn/lessons/{course.free_lesson.pk}/complete/")
        self.assertFalse(XPEvent.objects.filter(user=self.other_teacher).exists())


# ================================================================ Quiz, exercices, examens
class AttemptTests(LearningBase):
    def setUp(self):
        super().setUp()
        self.course = self.build_course()
        self.enroll(self.student, self.course)
        self.qz = self.make_quiz(self.course)
        self.as_user(self.student)

    def test_start_hides_correct_answers_and_resumes(self):
        res = self.start(self.qz.a)
        self.assertEqual(res.status_code, 201, res.data)
        self.assertEqual(len(res.data["questions"]), 3)
        for question in res.data["questions"]:
            self.assertNotIn("explanation", question)
            for choice in question["choices"]:
                self.assertNotIn("is_correct", choice)
        again = self.start(self.qz.a)
        self.assertEqual((again.status_code, again.data["id"]), (200, res.data["id"]))
        self.assertEqual(Attempt.objects.count(), 1)

    def test_auto_grading_pass_with_xp_and_badges(self):
        attempt = self.start(self.qz.a).data
        res = self.solve(self.qz, attempt["id"])
        self.assertEqual(res.status_code, 200, res.data)
        self.assertEqual(res.data["status"], "GRADED")
        self.assertEqual(float(res.data["score_percent"]), 100.0)
        self.assertTrue(res.data["passed"])
        self.assertTrue(XPEvent.objects.filter(user=self.student, reason="ASSESSMENT").exists())
        codes = set(UserBadge.objects.filter(user=self.student).values_list("badge__code", flat=True))
        self.assertTrue({"FIRST_QUIZ", "PERFECT_SCORE"} <= codes)
        self.assertTrue(Notification.objects.filter(user=self.student, kind="GRADE").exists())

    def test_auto_grading_fail_and_partial_credit(self):
        attempt = self.start(self.qz.a).data
        res = self.solve(self.qz, attempt["id"], correct=False)
        self.assertEqual(float(res.data["score_percent"]), 0.0)
        self.assertFalse(res.data["passed"])
        self.assertFalse(XPEvent.objects.filter(reason="ASSESSMENT").exists())
        second = self.start(self.qz.a).data
        self.answers(second["id"], [{"question": self.qz.q2.pk, "choices": [self.qz.ok2a.pk]}])
        res = self.client.post(f"/api/learn/attempts/{second['id']}/submit/")
        self.assertEqual(float(res.data["score"]), 1.0)  # moitié des points de la question à choix multiples

    def test_correction_policies(self):
        def attempt_result(policy, correct):
            Assessment.objects.filter(pk=self.qz.a.pk).update(correction_policy=policy)
            attempt = self.start(self.qz.a).data
            return self.solve(self.qz, attempt["id"], correct=correct).data

        shown = attempt_result("AFTER_SUBMIT", True)
        self.assertTrue(shown["corrections_visible"])
        self.assertIn("is_correct", shown["questions"][0]["choices"][0])
        self.assertEqual(shown["questions"][0]["explanation"], "Parce que 4.")
        Attempt.objects.all().delete()

        hidden = attempt_result("NONE", True)
        self.assertFalse(hidden["corrections_visible"])
        self.assertNotIn("is_correct", hidden["questions"][0]["choices"][0])
        self.assertNotIn("explanation", hidden["questions"][0])
        self.assertIsNotNone(hidden["questions"][0]["points_awarded"])
        Attempt.objects.all().delete()

        self.assertFalse(attempt_result("AFTER_PASS", False)["corrections_visible"])
        Attempt.objects.all().delete()
        self.assertTrue(attempt_result("AFTER_PASS", True)["corrections_visible"])

    def test_max_attempts(self):
        Assessment.objects.filter(pk=self.qz.a.pk).update(max_attempts=1)
        self.solve(self.qz, self.start(self.qz.a).data["id"], correct=False)
        res = self.start(self.qz.a)
        self.assertEqual((res.status_code, res.data["code"]), (409, "attempts_exhausted"))

    def test_retake_delay(self):
        Assessment.objects.filter(pk=self.qz.a.pk).update(retake_delay_hours=1)
        self.solve(self.qz, self.start(self.qz.a).data["id"], correct=False)
        res = self.start(self.qz.a)
        self.assertEqual((res.status_code, res.data["code"]), (409, "retake_delay"))
        self.assertIn("available_at", res.data)
        Attempt.objects.update(submitted_at=timezone.now() - timedelta(hours=2))
        self.assertEqual(self.start(self.qz.a).status_code, 201)

    def test_passed_exam_cannot_be_retaken_but_quiz_can(self):
        Assessment.objects.filter(pk=self.qz.a.pk).update(kind="EXAM")
        self.solve(self.qz, self.start(self.qz.a).data["id"])
        res = self.start(self.qz.a)
        self.assertEqual((res.status_code, res.data["code"]), (409, "already_passed"))
        Assessment.objects.filter(pk=self.qz.a.pk).update(kind="QUIZ")
        self.assertEqual(self.start(self.qz.a).status_code, 201)

    def test_exam_gives_more_xp_than_quiz(self):
        Assessment.objects.filter(pk=self.qz.a.pk).update(kind="EXAM")
        self.solve(self.qz, self.start(self.qz.a).data["id"])
        self.assertEqual(XPEvent.objects.get(user=self.student, reason="ASSESSMENT").amount, 100)

    def test_timed_attempt_closes_after_deadline(self):
        Assessment.objects.filter(pk=self.qz.a.pk).update(time_limit_minutes=10)
        attempt = self.start(self.qz.a).data
        self.assertIsNotNone(attempt["deadline"])
        self.assertGreater(attempt["seconds_remaining"], 0)
        Attempt.objects.filter(pk=attempt["id"]).update(deadline=timezone.now() - timedelta(minutes=5))
        res = self.answers(attempt["id"], [{"question": self.qz.q1.pk, "choices": [self.qz.ok1.pk]}])
        self.assertEqual((res.status_code, res.data["code"]), (409, "attempt_closed"))
        detail = self.client.get(f"/api/learn/attempts/{attempt['id']}/")
        self.assertEqual(detail.data["status"], "GRADED")
        self.assertEqual(float(detail.data["score_percent"]), 0.0)

    def test_close_expired_command(self):
        Assessment.objects.filter(pk=self.qz.a.pk).update(time_limit_minutes=10)
        attempt = self.start(self.qz.a).data
        Attempt.objects.filter(pk=attempt["id"]).update(deadline=timezone.now() - timedelta(minutes=5))
        call_command("close_expired_attempts", verbosity=0)
        self.assertEqual(Attempt.objects.get(pk=attempt["id"]).status, AttemptStatus.GRADED)

    def test_invalid_answers_are_rejected(self):
        attempt = self.start(self.qz.a).data["id"]
        self.assertEqual(self.answers(attempt, [{"question": 99999}]).status_code, 400)
        self.assertEqual(self.answers(attempt, [{"question": self.qz.q1.pk, "choices": [self.qz.ok2a.pk]}]).status_code, 400)
        self.assertEqual(self.answers(attempt, [{"question": self.qz.q1.pk, "choices": [self.qz.ok1.pk, self.qz.bad1.pk]}]).status_code, 400)

    def test_answers_locked_after_submit(self):
        attempt = self.start(self.qz.a).data["id"]
        self.solve(self.qz, attempt)
        res = self.answers(attempt, [{"question": self.qz.q3.pk, "text": "Autre"}])
        self.assertEqual(res.status_code, 409)

    def test_other_students_cannot_read_my_attempt(self):
        attempt = self.start(self.qz.a).data["id"]
        other = make_user("s2@e.com")
        self.as_user(other)
        self.assertEqual(self.client.get(f"/api/learn/attempts/{attempt}/").status_code, 404)
        self.assertEqual(self.answers(attempt, []).status_code, 404)

    def test_access_rules_free_unpublished_and_locked(self):
        other = make_user("s2@e.com")
        self.as_user(other)  # non inscrit
        res = self.start(self.qz.a)
        self.assertEqual((res.status_code, res.data["code"]), (403, "enrollment_required"))
        Assessment.objects.filter(pk=self.qz.a.pk).update(is_free=True)
        self.assertEqual(self.start(self.qz.a).status_code, 201)
        Assessment.objects.filter(pk=self.qz.a.pk).update(is_published=False)
        self.assertEqual(self.client.get(f"/api/learn/assessments/{self.qz.a.pk}/").status_code, 404)
        self.client.credentials()
        self.assertEqual(self.client.get(f"/api/learn/assessments/{self.qz.a.pk}/").status_code, 401)

    def test_assessment_info_and_course_list(self):
        self.make_quiz(self.course, published=False)
        self.solve(self.qz, self.start(self.qz.a).data["id"])
        info = self.client.get(f"/api/learn/assessments/{self.qz.a.pk}/").data
        self.assertEqual((info["questions_count"], info["total_points"], info["attempts_used"]), (3, 5, 1))
        self.assertTrue(info["passed"] and info["can_start"])
        listing = self.client.get(f"/api/learn/courses/{self.course.slug}/assessments/")
        self.assertEqual([a["id"] for a in listing.data], [self.qz.a.pk])  # le brouillon est masqué
        self.assertFalse(listing.data[0]["locked"])
        self.assertEqual(self.client.get("/api/me/attempts/").data["count"], 1)

    def test_premium_course_assessment_needs_grant(self):
        premium = self.build_course("Premium", is_premium=True, category=self.cat2)
        qz = self.make_quiz(premium)
        res = self.start(qz.a)
        self.assertEqual((res.status_code, res.data["code"]), (403, "premium_required"))


# ================================================================ Correction manuelle et fichiers
class ManualGradingTests(LearningBase):
    def setUp(self):
        super().setUp()
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        override = override_settings(PRIVATE_MEDIA_ROOT=self.tmp)
        override.enable()
        self.addCleanup(override.disable)
        self.course = self.build_course()
        self.enroll(self.student, self.course)
        self.a = Assessment.objects.create(course=self.course, title="Devoir", kind="EXERCISE", is_published=True, pass_score=60)
        self.q_open = Question.objects.create(assessment=self.a, kind="OPEN", prompt="Expliquez", points=4, order=1)
        self.q_file = Question.objects.create(assessment=self.a, kind="FILE", prompt="Déposez votre devoir", points=1, order=2)
        self.q_single = Question.objects.create(assessment=self.a, kind="SINGLE", prompt="Oui ?", points=1, order=3)
        self.yes = Choice.objects.create(question=self.q_single, text="Oui", is_correct=True)
        Choice.objects.create(question=self.q_single, text="Non")

    def submit_work(self, with_file=True):
        self.as_user(self.student)
        attempt = self.start(self.a).data["id"]
        self.answers(attempt, [
            {"question": self.q_open.pk, "text": "Ma réponse détaillée"},
            {"question": self.q_single.pk, "choices": [self.yes.pk]},
        ])
        answer_id = None
        if with_file:
            up = self.client.post(
                f"/api/learn/attempts/{attempt}/files/",
                {"question": self.q_file.pk, "file": SimpleUploadedFile("devoir.pdf", PDF)}, format="multipart",
            )
            self.assertEqual(up.status_code, 201, up.data)
            answer_id = up.data["answer_id"]
        res = self.client.post(f"/api/learn/attempts/{attempt}/submit/")
        return attempt, answer_id, res

    def test_manual_grading_flow(self):
        attempt, _, res = self.submit_work()
        self.assertEqual(res.data["status"], "SUBMITTED")
        self.assertNotIn("score_percent", res.data)  # pas de note avant correction
        blocked = self.start(self.a)
        self.assertEqual((blocked.status_code, blocked.data["code"]), (409, "grading_pending"))
        self.assertTrue(Notification.objects.filter(user=self.teacher, title="Travail à corriger").exists())

        self.as_user(self.other_teacher)
        self.assertEqual(self.client.get(f"/api/studio/attempts/{attempt}/").status_code, 404)
        self.assertEqual(self.client.post(f"/api/studio/attempts/{attempt}/grade/", {"answers": []}).status_code, 404)

        self.as_user(self.teacher)
        pending = self.client.get("/api/studio/attempts/?status=SUBMITTED")
        self.assertEqual([a["id"] for a in pending.data["results"]], [attempt])
        detail = self.client.get(f"/api/studio/attempts/{attempt}/")
        self.assertEqual(detail.data["student"]["name"], "Test User")
        self.assertIn("is_correct", detail.data["questions"][2]["choices"][0])

        self.assertEqual(self.client.post(f"/api/studio/attempts/{attempt}/grade/", {"answers": []}).status_code, 400)
        too_high = {"answers": [{"question": self.q_open.pk, "points": 5}, {"question": self.q_file.pk, "points": 1}]}
        self.assertEqual(self.client.post(f"/api/studio/attempts/{attempt}/grade/", too_high).status_code, 400)

        grade = {
            "answers": [
                {"question": self.q_open.pk, "points": 3, "feedback": "Bien, développez davantage."},
                {"question": self.q_file.pk, "points": 1},
            ],
            "feedback": "Bon travail.",
        }
        res = self.client.post(f"/api/studio/attempts/{attempt}/grade/", grade)
        self.assertEqual(res.status_code, 200, res.data)
        self.assertEqual(res.data["status"], "GRADED")
        self.assertAlmostEqual(float(res.data["score_percent"]), 100 * 5 / 6, places=1)
        self.assertTrue(res.data["passed"])

        self.as_user(self.student)
        result = self.client.get(f"/api/learn/attempts/{attempt}/").data
        self.assertEqual(result["feedback"], "Bon travail.")
        self.assertEqual(result["questions"][0]["feedback"], "Bien, développez davantage.")
        self.assertTrue(Notification.objects.filter(user=self.student, kind="GRADE").exists())
        self.assertTrue(XPEvent.objects.filter(user=self.student, reason="ASSESSMENT").exists())

    def test_regrading_does_not_duplicate_xp(self):
        attempt, _, _ = self.submit_work()
        self.as_user(self.teacher)
        grade = {"answers": [{"question": self.q_open.pk, "points": 4}, {"question": self.q_file.pk, "points": 1}]}
        self.client.post(f"/api/studio/attempts/{attempt}/grade/", grade)
        xp = self.xp(self.student)
        grade["answers"][0]["points"] = 2
        res = self.client.post(f"/api/studio/attempts/{attempt}/grade/", grade)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(self.xp(self.student), xp)
        self.assertEqual(XPEvent.objects.filter(reason="ASSESSMENT").count(), 1)

    def test_student_file_access_is_protected(self):
        attempt, answer_id, _ = self.submit_work()
        link = self.client.get(f"/api/answers/{answer_id}/link/")
        self.assertEqual(link.status_code, 200)
        url = link.data["url"]

        self.client.credentials()  # lien signé : pas besoin d'en-tête
        res = self.client.get(url)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(b"".join(res.streaming_content), PDF)
        res.close()
        self.assertEqual(self.client.get(url[:-3] + "xyz/").status_code, 403)

        self.as_user(make_user("s2@e.com"))
        self.assertEqual(self.client.get(f"/api/answers/{answer_id}/link/").status_code, 403)
        self.as_user(self.other_teacher)
        self.assertEqual(self.client.get(f"/api/answers/{answer_id}/link/").status_code, 403)
        self.as_user(self.teacher)
        self.assertEqual(self.client.get(f"/api/answers/{answer_id}/link/").status_code, 200)

    def test_student_upload_validation_and_lock(self):
        self.as_user(self.student)
        attempt = self.start(self.a).data["id"]
        post = lambda name, content, question=None: self.client.post(
            f"/api/learn/attempts/{attempt}/files/",
            {"question": question or self.q_file.pk, "file": SimpleUploadedFile(name, content)}, format="multipart",
        )
        self.assertEqual(post("virus.exe", b"MZ").status_code, 400)
        self.assertEqual(post("faux.pdf", b"pas un pdf").status_code, 400)
        self.assertEqual(post("devoir.pdf", PDF, question=self.q_open.pk).status_code, 400)  # pas une question fichier
        self.assertEqual(post("devoir.pdf", PDF).status_code, 201)
        self.assertEqual(post("devoir2.pdf", PDF).status_code, 201)  # remplace le précédent
        self.assertEqual(len(list((Path(self.tmp) / "answers" / str(attempt)).glob("*"))), 1)
        self.client.post(f"/api/learn/attempts/{attempt}/submit/")
        self.assertEqual(post("devoir3.pdf", PDF).status_code, 409)


# ================================================================ Studio : évaluations
class StudioAssessmentTests(LearningBase):
    def setUp(self):
        super().setUp()
        self.course = self.build_course(status=CourseStatus.DRAFT)

    def create_assessment(self, **extra):
        return self.client.post("/api/studio/assessments/", {"course": self.course.pk, "kind": "QUIZ", "title": "Quiz 1", **extra})

    def question(self, assessment_id, **extra):
        data = {"assessment": assessment_id, "kind": "SINGLE", "prompt": "Question ?", "points": 2, **extra}
        return self.client.post("/api/studio/questions/", data)

    def test_teacher_builds_a_quiz(self):
        self.as_user(self.teacher)
        a = self.create_assessment(time_limit_minutes=15, pass_score=80, is_free=True)
        self.assertEqual(a.status_code, 201, a.data)
        self.assertFalse(a.data["is_free"])  # réservé à l'admin
        self.assertFalse(a.data["is_published"])
        q = self.question(a.data["id"], choices=[{"text": "A", "is_correct": True}, {"text": "B"}])
        self.assertEqual(q.status_code, 201, q.data)
        self.assertEqual([c["text"] for c in q.data["choices"]], ["A", "B"])
        listing = self.client.get(f"/api/studio/assessments/?course={self.course.pk}")
        self.assertEqual(listing.data["results"][0]["questions_count"], 1)

    def test_question_validation_rules(self):
        self.as_user(self.teacher)
        aid = self.create_assessment().data["id"]
        two = [{"text": "A", "is_correct": True}, {"text": "B"}]
        self.assertEqual(self.question(aid, choices=[{"text": "A"}, {"text": "B"}]).status_code, 400)  # aucune bonne réponse
        self.assertEqual(self.question(aid, choices=[{"text": "A", "is_correct": True}, {"text": "B", "is_correct": True}]).status_code, 400)
        self.assertEqual(self.question(aid, choices=[{"text": "A", "is_correct": True}]).status_code, 400)  # moins de 2 choix
        self.assertEqual(self.question(aid, kind="MULTIPLE", choices=[{"text": "A", "is_correct": True}, {"text": "B", "is_correct": True}]).status_code, 201)
        self.assertEqual(self.question(aid, kind="TEXT", choices=two).status_code, 400)
        self.assertEqual(self.question(aid, kind="SINGLE", choices=two, accepted_answers=["x"]).status_code, 400)
        self.assertEqual(self.question(aid, kind="TEXT", accepted_answers=["Paris", "paris"]).status_code, 201)
        self.assertEqual(self.question(aid, kind="OPEN").status_code, 201)
        self.assertEqual(self.question(aid, points=0, kind="OPEN").status_code, 400)

    def test_update_replaces_choices_and_checks_kind(self):
        self.as_user(self.teacher)
        aid = self.create_assessment().data["id"]
        qid = self.question(aid, choices=[{"text": "A", "is_correct": True}, {"text": "B"}]).data["id"]
        res = self.client.patch(f"/api/studio/questions/{qid}/", {"choices": [{"text": "X", "is_correct": True}, {"text": "Y"}, {"text": "Z"}]})
        self.assertEqual(res.status_code, 200, res.data)
        self.assertEqual(sorted(Choice.objects.filter(question_id=qid).values_list("text", flat=True)), ["X", "Y", "Z"])
        self.assertEqual(self.client.patch(f"/api/studio/questions/{qid}/", {"kind": "TEXT"}).status_code, 400)

    def test_ownership_and_roles(self):
        self.as_user(self.other_teacher)
        self.assertEqual(self.create_assessment().status_code, 400)  # formation d'un autre formateur
        self.as_user(self.student)
        self.assertEqual(self.client.get("/api/studio/assessments/").status_code, 403)
        self.as_user(self.teacher)
        aid = self.create_assessment().data["id"]
        self.as_user(self.other_teacher)
        self.assertEqual(self.client.get(f"/api/studio/assessments/{aid}/").status_code, 404)
        self.assertEqual(self.question(aid).status_code, 400)

    def test_module_must_belong_to_the_course(self):
        other = self.build_course("Autre cours", category=self.cat2)
        self.as_user(self.teacher)
        self.assertEqual(self.create_assessment(module=other.module1.pk).status_code, 400)
        self.assertEqual(self.create_assessment(module=self.course.module1.pk).status_code, 201)

    def test_admin_can_flag_free_assessment(self):
        self.as_user(self.admin)
        self.assertTrue(self.create_assessment(is_free=True).data["is_free"])

    def test_locked_during_review_and_after_attempts(self):
        self.as_user(self.teacher)
        aid = self.create_assessment().data["id"]
        qid = self.question(aid, kind="OPEN").data["id"]
        Course.objects.filter(pk=self.course.pk).update(status=CourseStatus.PENDING_REVIEW)
        self.assertEqual(self.create_assessment().status_code, 403)
        Course.objects.filter(pk=self.course.pk).update(status=CourseStatus.PUBLISHED)
        Assessment.objects.filter(pk=aid).update(is_published=True)
        self.enroll(self.student, self.course)
        self.as_user(self.student)
        self.assertEqual(self.client.post(f"/api/learn/assessments/{aid}/start/").status_code, 201)
        self.as_user(self.teacher)
        self.assertEqual(self.client.patch(f"/api/studio/questions/{qid}/", {"prompt": "Modifiée"}).status_code, 400)
        self.assertEqual(self.client.delete(f"/api/studio/assessments/{aid}/").status_code, 400)
        self.assertEqual(self.client.patch(f"/api/studio/assessments/{aid}/", {"title": "Nouveau titre"}).status_code, 200)

    def test_delete_without_attempts(self):
        self.as_user(self.teacher)
        aid = self.create_assessment().data["id"]
        self.assertEqual(self.client.delete(f"/api/studio/assessments/{aid}/").status_code, 204)


# ================================================================ Gamification
class GamificationTests(LearningBase):
    def test_level_formula(self):
        self.assertEqual([services.level_for_xp(x) for x in (0, 49, 50, 199, 200, 450)], [1, 1, 2, 2, 3, 4])
        self.assertEqual(services.level_bounds(2), (50, 200))

    def test_level_up_notification(self):
        services.award_xp(self.student, 60, "TEST", "t", 1)
        self.assertEqual(UserStats.objects.get(user=self.student).level, 2)
        self.assertTrue(Notification.objects.filter(user=self.student, title="Niveau 2 atteint !").exists())
        self.assertFalse(services.award_xp(self.student, 60, "TEST", "t", 1))  # même référence : refusé

    def test_leaderboard_privacy_and_periods(self):
        s1 = make_user("s1@e.com", show_in_leaderboard=True)
        s2 = make_user("s2@e.com", show_in_leaderboard=True)
        s3 = make_user("s3@e.com")  # n'a pas accepté
        services.award_xp(s1, 300, "TEST", "t", 1)
        services.award_xp(s2, 100, "TEST", "t", 1)
        services.award_xp(s3, 500, "TEST", "t", 1)
        self.as_user(s2)
        res = self.client.get("/api/learn/leaderboard/")
        self.assertEqual([(e["rank"], e["xp"]) for e in res.data["entries"]], [(1, 300), (2, 100)])
        self.assertEqual(res.data["entries"][0]["display_name"], "Test U.")
        self.assertNotIn("email", res.data["entries"][0])
        self.assertEqual((res.data["me"]["rank"], res.data["me"]["xp"]), (2, 100))
        self.as_user(s3)
        me = self.client.get("/api/learn/leaderboard/").data["me"]
        self.assertEqual((me["rank"], me["visible"]), (None, False))
        XPEvent.objects.filter(user=s1).update(created_at=timezone.now() - timedelta(days=40))
        week = self.client.get("/api/learn/leaderboard/?period=week").data
        self.assertEqual([e["xp"] for e in week["entries"]], [100])
        month = self.client.get("/api/learn/leaderboard/?period=month").data
        self.assertEqual([e["xp"] for e in month["entries"]], [100])

    def test_gamification_summary_lists_badges(self):
        course = self.build_course()
        self.as_user(self.student)
        self.client.post(f"/api/learn/lessons/{course.free_lesson.pk}/complete/")
        res = self.client.get("/api/me/gamification/")
        earned = {b["code"] for b in res.data["badges"] if b["earned"]}
        self.assertIn("FIRST_LESSON", earned)
        self.assertEqual(len(res.data["badges"]), len(services.BADGES))
        self.assertGreaterEqual(res.data["xp"]["total"], 10)

    def test_seed_badges_is_idempotent(self):
        call_command("seed_badges", verbosity=0)
        self.assertEqual(Badge.objects.count(), len(services.BADGES))

    def test_admin_tunes_badges(self):
        badge = Badge.objects.get(code="FIRST_LESSON")
        self.as_user(self.teacher)
        self.assertEqual(self.client.patch(f"/api/admin/badges/{badge.pk}/", {"name": "Pirate"}).status_code, 403)
        self.as_user(self.admin)
        res = self.client.patch(f"/api/admin/badges/{badge.pk}/", {"name": "Premier pas !", "is_active": False, "code": "X"})
        self.assertEqual(res.status_code, 200)
        badge.refresh_from_db()
        self.assertEqual((badge.name, badge.is_active, badge.code), ("Premier pas !", False, "FIRST_LESSON"))
        course = self.build_course()
        self.as_user(self.student)
        self.client.post(f"/api/learn/lessons/{course.free_lesson.pk}/complete/")
        self.assertFalse(UserBadge.objects.filter(user=self.student, badge=badge).exists())

    def test_challenges(self):
        course = self.build_course()
        self.as_user(self.admin)
        now = timezone.now()
        payload = {
            "title": "Première leçon", "metric": "LESSONS_COMPLETED", "target": 1, "reward_xp": 100,
            "starts_at": (now - timedelta(hours=1)).isoformat(), "ends_at": (now + timedelta(days=1)).isoformat(),
        }
        created = self.client.post("/api/admin/challenges/", payload)
        self.assertEqual(created.status_code, 201, created.data)
        bad = self.client.post("/api/admin/challenges/", {**payload, "ends_at": (now - timedelta(days=1)).isoformat()})
        self.assertEqual(bad.status_code, 400)

        self.as_user(self.student)
        before = self.client.get("/api/learn/challenges/").data[0]
        self.assertEqual((before["progress"], before["completed"]), (0, False))
        self.client.post(f"/api/learn/lessons/{course.free_lesson.pk}/complete/")
        after = self.client.get("/api/learn/challenges/").data[0]
        self.assertEqual((after["progress"], after["completed"]), (1, True))
        self.assertEqual(XPEvent.objects.get(user=self.student, reason="CHALLENGE").amount, 100)

        self.as_user(self.admin)
        cid = created.data["id"]
        self.assertEqual(self.client.delete(f"/api/admin/challenges/{cid}/").status_code, 400)
        self.assertEqual(self.client.delete(f"/api/admin/challenges/{cid}/?confirm=true").status_code, 204)
        self.as_user(self.student)
        self.assertEqual(self.client.post("/api/admin/challenges/", payload).status_code, 403)


# ================================================================ Notifications, tableau de bord, statistiques
class NotificationTests(LearningBase):
    def test_list_read_and_filters(self):
        services.notify(self.student, "GRADE", "Note")
        services.notify(self.student, "ACHIEVEMENT", "Badge")
        services.notify(self.teacher, "COURSE", "Autre personne")
        self.as_user(self.student)
        res = self.client.get("/api/me/notifications/")
        self.assertEqual((res.data["count"], res.data["unread_count"]), (2, 2))
        first = res.data["results"][0]["id"]
        self.assertEqual(self.client.post(f"/api/me/notifications/{first}/read/").status_code, 200)
        self.assertEqual(self.client.get("/api/me/notifications/?unread=1").data["count"], 1)
        self.assertEqual(self.client.post("/api/me/notifications/read-all/").data["marked"], 1)
        self.assertEqual(self.client.get("/api/me/notifications/").data["unread_count"], 0)
        foreign = Notification.objects.get(user=self.teacher).pk
        self.assertEqual(self.client.post(f"/api/me/notifications/{foreign}/read/").status_code, 404)

    def test_notification_settings_silence_a_category(self):
        self.as_user(self.student)
        self.assertTrue(self.client.get("/api/me/notification-settings/").data["notify_grades"])
        res = self.client.patch("/api/me/notification-settings/", {"notify_grades": False})
        self.assertFalse(res.data["notify_grades"])
        self.assertIsNone(services.notify(self.student, "GRADE", "Silence"))
        self.assertIsNotNone(services.notify(self.student, "ACHIEVEMENT", "Reste actif"))

    def test_course_review_circuit_notifies(self):
        course = self.build_course(status=CourseStatus.DRAFT)
        self.as_user(self.teacher)
        self.client.post(f"/api/studio/courses/{course.pk}/submit/")
        self.assertTrue(Notification.objects.filter(user=self.admin, kind="ADMIN", title="Formation à valider").exists())
        self.as_user(self.admin)
        self.client.post(f"/api/studio/courses/{course.pk}/reject/", {"note": "Trop court"})
        note = Notification.objects.get(user=self.teacher, title="Formation refusée")
        self.assertIn("Trop court", note.message)
        self.as_user(self.teacher)
        self.client.post(f"/api/studio/courses/{course.pk}/submit/")
        self.as_user(self.admin)
        self.client.post(f"/api/studio/courses/{course.pk}/publish/")
        self.assertTrue(Notification.objects.filter(user=self.teacher, title="Formation publiée").exists())


class DashboardTests(LearningBase):
    def test_dashboard(self):
        a = self.build_course("Cours A")
        b = self.build_course("Cours B", instructor=self.other_teacher, category=self.cat2)
        self.enroll(self.student, a)
        self.as_user(self.student)
        self.client.post(f"/api/learn/lessons/{a.free_lesson.pk}/complete/")
        res = self.client.get("/api/me/dashboard/")
        self.assertEqual(res.status_code, 200, res.data)
        d = res.data
        self.assertEqual((d["greeting_name"], d["courses_enrolled"], d["courses_completed"], d["lessons_completed"]), ("Test", 1, 0, 1))
        self.assertEqual([c["slug"] for c in d["in_progress"]], [a.slug])
        self.assertEqual(d["in_progress"][0]["percent"], 50)
        self.assertEqual((d["continue"]["course_slug"], d["continue"]["lesson_id"]), (a.slug, a.locked_lesson.pk))
        self.assertEqual([c["slug"] for c in d["recommended"]], [b.slug])
        self.assertGreaterEqual(d["xp"]["total"], 10)
        self.assertGreaterEqual(d["notifications_unread"], 1)
        self.assertEqual(d["last_lesson"]["lesson_id"], a.free_lesson.pk)

    def test_dashboard_for_new_student(self):
        self.build_course()
        self.as_user(self.student)
        d = self.client.get("/api/me/dashboard/").data
        self.assertEqual((d["courses_enrolled"], d["in_progress"], d["continue"]), (0, [], None))
        self.assertEqual(len(d["recommended"]), 1)


class TeacherFollowUpTests(LearningBase):
    def test_students_and_stats(self):
        course = self.build_course()
        qz = self.make_quiz(course)
        s2 = make_user("s2@e.com")
        self.enroll(self.student, course)
        self.enroll(s2, course)
        self.as_user(self.student)
        for lesson in (course.free_lesson, course.locked_lesson):
            self.client.post(f"/api/learn/lessons/{lesson.pk}/complete/")
        self.solve(qz, self.start(qz.a).data["id"])

        self.as_user(self.teacher)
        students = self.client.get(f"/api/studio/courses/{course.pk}/students/")
        self.assertEqual(students.status_code, 200, students.data)
        rows = {r["user"]["id"]: r for r in students.data["results"]}
        self.assertEqual((rows[self.student.pk]["percent"], rows[self.student.pk]["completed"]), (100, True))
        self.assertEqual(rows[self.student.pk]["average_score_percent"], 100.0)
        self.assertEqual((rows[s2.pk]["percent"], rows[s2.pk]["completed"]), (0, False))
        self.assertNotIn("email", rows[s2.pk]["user"])

        stats = self.client.get(f"/api/studio/courses/{course.pk}/stats/").data
        self.assertEqual((stats["enrollments"], stats["completions"], stats["completion_rate_percent"]), (2, 1, 50.0))
        self.assertEqual(stats["assessments"][0]["attempts"], 1)
        self.assertEqual(stats["assessments"][0]["pass_rate_percent"], 100.0)

        self.as_user(self.other_teacher)
        self.assertEqual(self.client.get(f"/api/studio/courses/{course.pk}/students/").status_code, 404)
        self.assertEqual(self.client.get(f"/api/studio/courses/{course.pk}/stats/").status_code, 404)
        self.as_user(self.student)
        self.assertEqual(self.client.get(f"/api/studio/courses/{course.pk}/students/").status_code, 403)
        self.as_user(self.admin)
        self.assertEqual(self.client.get(f"/api/studio/courses/{course.pk}/stats/").status_code, 200)
