import logging
import math
import re
import unicodedata
from datetime import timedelta
from decimal import Decimal

from django.db import transaction
from django.db.models import Sum
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from accounts.models import ADMIN_ROLES, Role, User
from courses.models import CourseStatus, Lesson
from courses.services import has_full_access, is_course_staff

from .models import (
    Answer, Assessment, AssessmentKind, Attempt, AttemptStatus, Badge, Challenge, ChallengeMetric,
    CourseCompletion, LessonProgress, Notification, NotificationSettings, QuestionKind,
    UserBadge, UserStats, XPEvent,
)

logger = logging.getLogger(__name__)

XP_LESSON = 10
XP_COURSE = 200
XP_ASSESSMENT = {"QUIZ": 25, "EXERCISE": 30, "EXAM": 100}
GRACE_SECONDS = 15  # tolérance réseau après l'échéance d'un examen chronométré

BADGES = [
    ("FIRST_LESSON", "Premier pas", "Terminer votre première leçon.", "footprints", 10),
    ("LESSONS_10", "Apprenti assidu", "Terminer 10 leçons.", "book-open", 25),
    ("LESSONS_50", "Étudiant passionné", "Terminer 50 leçons.", "book-marked", 75),
    ("FIRST_QUIZ", "Premier quiz réussi", "Réussir un quiz ou un exercice.", "check-circle", 20),
    ("FIRST_EXAM", "Examen réussi", "Réussir un examen.", "award", 50),
    ("PERFECT_SCORE", "Sans faute", "Obtenir 100 % à une évaluation.", "star", 40),
    ("FIRST_COURSE", "Formation terminée", "Terminer une formation.", "graduation-cap", 100),
    ("THREE_COURSES", "Triple réussite", "Terminer 3 formations.", "trophy", 200),
    ("LEVEL_5", "Niveau 5", "Atteindre le niveau 5.", "zap", 50),
]


# ============================================================ Notifications
CATEGORY_FLAGS = {"GRADE": "notify_grades", "ACHIEVEMENT": "notify_achievements", "COURSE": "notify_courses", "COMMUNITY": "notify_community"}


def notify(user, kind, title, message="", link=""):
    flag = CATEGORY_FLAGS.get(kind)
    if flag:
        prefs = NotificationSettings.objects.filter(user=user).first()
        if prefs is not None and not getattr(prefs, flag):
            return None
    return Notification.objects.create(user=user, kind=kind, title=title[:200], message=message, link=link[:255])


def notify_course_event(course, event, actor=None):
    """Notifications du circuit de validation des formations."""
    link = f"/studio/courses/{course.pk}"
    if event == "submitted":
        from siteconfig.services import site

        if not site().notify_admins_course_reviews:
            return
        for admin in User.objects.filter(role__in=ADMIN_ROLES, is_active=True).exclude(pk=getattr(actor, "pk", None)):
            notify(admin, "ADMIN", "Formation à valider", f"« {course.title} » est en attente de validation.", link)
        return
    if actor is not None and actor.pk == course.instructor_id:
        return
    messages = {
        "published": ("Formation publiée", f"« {course.title} » est maintenant publiée."),
        "rejected": ("Formation refusée", f"« {course.title} » a été refusée : {course.review_note}"),
        "unpublished": ("Formation dépubliée", f"« {course.title} » a été dépubliée."),
    }
    title, message = messages[event]
    notify(course.instructor, "COURSE", title, message, link)


# ============================================================ XP, niveaux, badges, défis
def level_for_xp(xp):
    return 1 + math.isqrt(xp // 50)


def level_bounds(level):
    return 50 * (level - 1) ** 2, 50 * level ** 2


def stats_for(user):
    stats, _ = UserStats.objects.get_or_create(user=user)
    return stats


def award_xp(user, amount, reason, ref_type="", ref_id=0):
    """Attribue des XP une seule fois par (raison, référence). Réservé aux comptes ÉTUDIANT."""
    if user.role != Role.ETUDIANT:
        return False
    with transaction.atomic():
        _, created = XPEvent.objects.get_or_create(
            user=user, reason=reason, ref_type=ref_type, ref_id=ref_id, defaults={"amount": amount}
        )
        if not created:
            return False
        stats, _ = UserStats.objects.select_for_update().get_or_create(user=user)
        old_level = stats.level
        stats.total_xp += amount
        stats.level = level_for_xp(stats.total_xp)
        stats.save(update_fields=["total_xp", "level"])
    if stats.level > old_level:
        notify(user, "ACHIEVEMENT", f"Niveau {stats.level} atteint !", f"Vous avez {stats.total_xp} XP.", "/profil/progression")
    return True


def check_badges(user):
    if user.role != Role.ETUDIANT:
        return []
    awarded = []
    for _ in range(3):  # une récompense en XP peut débloquer un badge de niveau
        lessons = LessonProgress.objects.filter(user=user, completed_at__isnull=False).count()
        passed = Attempt.objects.filter(user=user, passed=True)
        quizzes = passed.exclude(assessment__kind=AssessmentKind.EXAM).values("assessment").distinct().count()
        exams = passed.filter(assessment__kind=AssessmentKind.EXAM).values("assessment").distinct().count()
        perfect = Attempt.objects.filter(user=user, status=AttemptStatus.GRADED, score_percent__gte=100).exists()
        courses = CourseCompletion.objects.filter(user=user).count()
        level = UserStats.objects.filter(user=user).values_list("level", flat=True).first() or 1
        conditions = {
            "FIRST_LESSON": lessons >= 1, "LESSONS_10": lessons >= 10, "LESSONS_50": lessons >= 50,
            "FIRST_QUIZ": quizzes >= 1, "FIRST_EXAM": exams >= 1, "PERFECT_SCORE": perfect,
            "FIRST_COURSE": courses >= 1, "THREE_COURSES": courses >= 3, "LEVEL_5": level >= 5,
        }
        owned = set(UserBadge.objects.filter(user=user).values_list("badge__code", flat=True))
        new = []
        for code, ok in conditions.items():
            if not ok or code in owned:
                continue
            badge = Badge.objects.filter(code=code, is_active=True).first()
            if badge is None:
                continue
            _, created = UserBadge.objects.get_or_create(user=user, badge=badge)
            if created:
                new.append(badge)
                notify(user, "ACHIEVEMENT", f"Nouveau badge : {badge.name}", badge.description, "/profil/badges")
                if badge.xp_reward:
                    award_xp(user, badge.xp_reward, "BADGE", "badge", badge.pk)
        awarded += new
        if not new:
            break
    return awarded


def challenge_value(user, challenge):
    start, end = challenge.starts_at, challenge.ends_at
    if challenge.metric == ChallengeMetric.LESSONS_COMPLETED:
        return LessonProgress.objects.filter(user=user, completed_at__gte=start, completed_at__lte=end).count()
    if challenge.metric == ChallengeMetric.ASSESSMENTS_PASSED:
        return Attempt.objects.filter(user=user, passed=True, graded_at__gte=start, graded_at__lte=end).count()
    total = (
        XPEvent.objects.filter(user=user, created_at__gte=start, created_at__lte=end)
        .exclude(reason="CHALLENGE")
        .aggregate(total=Sum("amount"))["total"]
    )
    return total or 0


def evaluate_challenges(user):
    if user.role != Role.ETUDIANT:
        return []
    now = timezone.now()
    done = []
    for challenge in Challenge.objects.filter(is_active=True, starts_at__lte=now, ends_at__gte=now):
        if challenge_value(user, challenge) >= challenge.target:
            if award_xp(user, challenge.reward_xp, "CHALLENGE", "challenge", challenge.pk):
                done.append(challenge)
                notify(user, "ACHIEVEMENT", f"Défi réussi : {challenge.title}", f"+{challenge.reward_xp} XP", "/defis")
    return done


# ============================================================ Progression
def ordered_lessons(course):
    return (
        Lesson.objects.filter(chapter__module__course=course)
        .select_related("chapter__module")
        .order_by("chapter__module__order", "chapter__module_id", "chapter__order", "chapter_id", "order", "id")
    )


def completed_lesson_ids(user, course):
    return set(
        LessonProgress.objects.filter(
            user=user, lesson__chapter__module__course=course, completed_at__isnull=False
        ).values_list("lesson_id", flat=True)
    )


def required_assessments(course):
    return list(Assessment.objects.filter(course=course, is_required=True, is_published=True))


def passed_assessment_ids(user, assessment_ids):
    return set(
        Attempt.objects.filter(user=user, passed=True, assessment_id__in=assessment_ids)
        .values_list("assessment_id", flat=True)
    )


def course_progress(user, course):
    lessons = list(ordered_lessons(course))
    done = completed_lesson_ids(user, course)
    required = required_assessments(course)
    passed = passed_assessment_ids(user, [a.pk for a in required])

    modules = []
    for module in course.modules.all():
        mod_lessons = [lesson for lesson in lessons if lesson.chapter.module_id == module.pk]
        mod_required = [a for a in required if a.module_id == module.pk]
        completed_n = sum(1 for lesson in mod_lessons if lesson.pk in done)
        pending = [a for a in mod_required if a.pk not in passed]
        modules.append({
            "id": module.pk, "title": module.title, "total_lessons": len(mod_lessons),
            "completed_lessons": completed_n, "pending_required_assessments": len(pending),
            "completed": bool(mod_lessons or mod_required) and completed_n == len(mod_lessons) and not pending,
        })
    course_level_pending = [a for a in required if a.module_id is None and a.pk not in passed]
    pending_total = len([a for a in required if a.pk not in passed])
    all_done = bool(lessons) and all(lesson.pk in done for lesson in lessons)

    full = has_full_access(user, course)
    next_lesson = None
    for lesson in lessons:
        accessible = full or lesson.is_free or lesson.chapter.module.is_free_preview
        if accessible and lesson.pk not in done:
            next_lesson = lesson.pk
            break
    last = (
        LessonProgress.objects.filter(user=user, lesson__chapter__module__course=course)
        .order_by("-last_viewed_at").values_list("lesson_id", flat=True).first()
    )
    return {
        "total_lessons": len(lessons),
        "completed_lessons": len([lesson for lesson in lessons if lesson.pk in done]),
        "percent": int(len([lesson for lesson in lessons if lesson.pk in done]) * 100 / len(lessons)) if lessons else 0,
        "required_assessments_pending": pending_total,
        "completed": all_done and not pending_total and not course_level_pending,
        "modules": modules,
        "last_lesson_id": last,
        "next_lesson_id": next_lesson,
        "completed_lesson_ids": sorted(lesson.pk for lesson in lessons if lesson.pk in done),
    }


def touch_lesson(user, lesson):
    course = lesson.chapter.module.course
    if is_course_staff(user, course):
        return
    progress, created = LessonProgress.objects.get_or_create(user=user, lesson=lesson)
    if not created:
        progress.last_viewed_at = timezone.now()
        progress.save(update_fields=["last_viewed_at"])


def refresh_completion(user, course):
    if is_course_staff(user, course) or course.status != CourseStatus.PUBLISHED:
        return False
    if CourseCompletion.objects.filter(user=user, course=course).exists():
        return False
    if not course_progress(user, course)["completed"]:
        return False
    _, created = CourseCompletion.objects.get_or_create(user=user, course=course)
    if created:
        award_xp(user, XP_COURSE, "COURSE", "course", course.pk)
        notify(user, "ACHIEVEMENT", "Formation terminée !", f"Bravo, vous avez terminé « {course.title} ».", f"/formations/{course.slug}")
    return created


def after_progress(user, course):
    refresh_completion(user, course)
    check_badges(user)
    evaluate_challenges(user)
    try:  # le certificat est délivré dès que les critères configurés sont remplis
        from certificates.services import try_issue

        try_issue(user, course)
    except Exception:  # pragma: no cover - ne doit jamais bloquer la progression de l'étudiant
        logger.exception("Délivrance automatique du certificat impossible")


def complete_lesson(user, lesson):
    course = lesson.chapter.module.course
    progress, _ = LessonProgress.objects.get_or_create(user=user, lesson=lesson)
    if progress.completed_at is None:
        progress.completed_at = timezone.now()
        progress.save(update_fields=["completed_at"])
    if not is_course_staff(user, course):
        award_xp(user, XP_LESSON, "LESSON", "lesson", lesson.pk)
        after_progress(user, course)
    return progress


def uncomplete_lesson(user, lesson):
    LessonProgress.objects.filter(user=user, lesson=lesson).update(completed_at=None)


# ============================================================ Évaluations : accès et tentatives
def normalize(text):
    text = unicodedata.normalize("NFKD", text or "")
    text = "".join(c for c in text if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", text).strip().casefold()


def is_manual(question):
    return question.kind in (QuestionKind.OPEN, QuestionKind.FILE) or (
        question.kind == QuestionKind.TEXT and not question.accepted_answers
    )


def assessment_access_error(user, assessment):
    """Retourne None si l'accès est autorisé, sinon un dict {code, detail}."""
    course = assessment.course
    if is_course_staff(user, course):
        return None
    from moderation.services import active_restriction, restriction_payload

    sanction = active_restriction(user, "COURSES")
    if sanction is not None:
        return restriction_payload(sanction)
    if course.status != CourseStatus.PUBLISHED or not assessment.is_published:
        return {"code": "unavailable", "detail": "Cette évaluation n'est pas disponible."}
    if assessment.is_free or has_full_access(user, course):
        return None
    if course.is_premium:
        return {"code": "premium_required", "detail": "Cette évaluation est réservée aux abonnés Premium."}
    return {"code": "enrollment_required", "detail": "Inscrivez-vous à la formation pour passer cette évaluation."}


def start_blocker(user, assessment):
    """Règles pour démarrer une nouvelle tentative. Retourne None si c'est possible."""
    if not assessment.questions.exists():
        return {"code": "no_questions", "detail": "Cette évaluation ne contient pas encore de questions."}
    attempts = list(Attempt.objects.filter(user=user, assessment=assessment))
    if any(a.status == AttemptStatus.SUBMITTED for a in attempts):
        return {"code": "grading_pending", "detail": "Votre précédente tentative est en attente de correction."}
    if assessment.kind == AssessmentKind.EXAM and any(a.passed for a in attempts):
        return {"code": "already_passed", "detail": "Vous avez déjà réussi cet examen."}
    if assessment.max_attempts is not None and len(attempts) >= assessment.max_attempts:
        return {"code": "attempts_exhausted", "detail": "Nombre maximal de tentatives atteint."}
    last = max((a for a in attempts if a.submitted_at), key=lambda a: a.submitted_at, default=None)
    if last and assessment.retake_delay_hours:
        available_at = last.submitted_at + timedelta(hours=assessment.retake_delay_hours)
        if timezone.now() < available_at:
            return {
                "code": "retake_delay", "available_at": available_at,
                "detail": "Vous devez attendre avant de repasser cette évaluation.",
            }
    return None


def finalize_if_expired(attempt):
    if attempt.status != AttemptStatus.IN_PROGRESS or not attempt.deadline:
        return attempt
    if timezone.now() > attempt.deadline + timedelta(seconds=GRACE_SECONDS):
        submit_attempt(attempt, at=attempt.deadline)
    return attempt


def close_expired(user=None):
    qs = Attempt.objects.filter(
        status=AttemptStatus.IN_PROGRESS, deadline__lt=timezone.now() - timedelta(seconds=GRACE_SECONDS)
    )
    if user is not None:
        qs = qs.filter(user=user)
    count = 0
    for attempt in qs.select_related("assessment__course", "user"):
        finalize_if_expired(attempt)
        count += 1
    return count


def start_attempt(user, assessment):
    close_expired(user)
    current = Attempt.objects.filter(user=user, assessment=assessment, status=AttemptStatus.IN_PROGRESS).first()
    if current:
        return current, False
    with transaction.atomic():
        number = Attempt.objects.filter(user=user, assessment=assessment).count() + 1
        total = assessment.questions.aggregate(total=Sum("points"))["total"] or 0
        now = timezone.now()
        deadline = now + timedelta(minutes=assessment.time_limit_minutes) if assessment.time_limit_minutes else None
        attempt = Attempt.objects.create(
            user=user, assessment=assessment, number=number, deadline=deadline, total_points=Decimal(total)
        )
    return attempt, True


def can_edit_answers(attempt):
    if attempt.status != AttemptStatus.IN_PROGRESS:
        return False
    return not attempt.deadline or timezone.now() <= attempt.deadline + timedelta(seconds=GRACE_SECONDS)


def auto_grade(attempt):
    """Corrige automatiquement ce qui peut l'être. Retourne True si une correction manuelle est nécessaire."""
    questions = list(attempt.assessment.questions.prefetch_related("choices"))
    answers = {a.question_id: a for a in attempt.answers.prefetch_related("selected_choices")}
    needs_manual = False
    for question in questions:
        answer = answers.get(question.pk)
        if question.kind in (QuestionKind.SINGLE, QuestionKind.MULTIPLE):
            correct = {c.pk for c in question.choices.all() if c.is_correct}
            selected = {c.pk for c in answer.selected_choices.all()} if answer else set()
            if question.kind == QuestionKind.SINGLE:
                ratio = Decimal(1) if correct and selected == correct else Decimal(0)
            else:
                good, bad = len(selected & correct), len(selected - correct)
                ratio = max(Decimal(0), Decimal(good - bad) / Decimal(len(correct))) if correct else Decimal(0)
            points, ok = (Decimal(question.points) * ratio).quantize(Decimal("0.01")), selected == correct
        elif question.kind == QuestionKind.TEXT and question.accepted_answers:
            given = normalize(answer.text) if answer else ""
            ok = bool(given) and given in {normalize(a) for a in question.accepted_answers}
            points = Decimal(question.points) if ok else Decimal(0)
        else:
            needs_manual = True
            continue
        if answer is None:
            answer = Answer(attempt=attempt, question=question)
        answer.points, answer.is_correct = points, ok
        answer.save()
    return needs_manual


def submit_attempt(attempt, at=None):
    if attempt.status != AttemptStatus.IN_PROGRESS:
        return attempt
    with transaction.atomic():
        attempt.submitted_at = at or timezone.now()
        needs_manual = auto_grade(attempt)
        if needs_manual:
            attempt.status = AttemptStatus.SUBMITTED
            attempt.save(update_fields=["submitted_at", "status"])
        else:
            attempt.save(update_fields=["submitted_at"])
            finalize_grade(attempt)
    if attempt.status == AttemptStatus.SUBMITTED:
        course = attempt.assessment.course
        notify(
            course.instructor, "COURSE", "Travail à corriger",
            f"{attempt.user.full_name} a soumis « {attempt.assessment.title} ».", f"/studio/attempts/{attempt.pk}",
        )
    return attempt


def finalize_grade(attempt, graded_by=None):
    answers = {a.question_id: a for a in attempt.answers.all()}
    total = Decimal(0)
    for question in attempt.assessment.questions.all():
        answer = answers.get(question.pk)
        if answer is not None and answer.points is not None:
            total += answer.points
    total_points = attempt.total_points or Decimal(0)
    percent = min(Decimal(100), (total / total_points * 100)) if total_points else Decimal(0)
    percent = percent.quantize(Decimal("0.01"))
    attempt.score, attempt.score_percent = total, percent
    attempt.passed = percent >= attempt.assessment.pass_score
    attempt.status = AttemptStatus.GRADED
    attempt.graded_at = timezone.now()
    attempt.graded_by = graded_by
    attempt.save()
    after_grading(attempt)
    return attempt


def after_grading(attempt):
    user, assessment = attempt.user, attempt.assessment
    outcome = "réussie" if attempt.passed else "non réussie"
    notify(
        user, "GRADE", f"Résultat : {assessment.title}",
        f"Évaluation {outcome} — {attempt.score_percent} %.", f"/evaluations/tentatives/{attempt.pk}",
    )
    course = assessment.course
    if is_course_staff(user, course):
        return
    if attempt.passed:
        award_xp(user, XP_ASSESSMENT[assessment.kind], "ASSESSMENT", "assessment", assessment.pk)
    after_progress(user, course)


def apply_manual_grades(attempt, items, feedback, grader):
    questions = {q.pk: q for q in attempt.assessment.questions.all()}
    answers = {a.question_id: a for a in attempt.answers.all()}
    errors = {}
    graded = {}
    for item in items:
        question = questions.get(item["question"])
        if question is None:
            errors[str(item["question"])] = "Question inconnue pour cette évaluation."
        elif item["points"] < 0 or item["points"] > question.points:
            errors[str(question.pk)] = f"Les points doivent être compris entre 0 et {question.points}."
        else:
            graded[question.pk] = item
    if errors:
        raise ValidationError({"answers": errors})
    missing = [
        q.pk for q in questions.values()
        if is_manual(q) and q.pk not in graded and (q.pk not in answers or answers[q.pk].points is None)
    ]
    if missing:
        raise ValidationError({"detail": "Notez toutes les questions à correction manuelle.", "missing": missing})
    with transaction.atomic():
        for qid, item in graded.items():
            question = questions[qid]
            answer = answers.get(qid) or Answer(attempt=attempt, question=question)
            answer.points = item["points"]
            answer.is_correct = item["points"] == question.points
            if item.get("feedback") is not None:
                answer.feedback = item["feedback"]
            answer.save()
        if feedback is not None:
            attempt.feedback = feedback
        finalize_grade(attempt, graded_by=grader)
    return attempt
