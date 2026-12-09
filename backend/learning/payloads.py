from django.utils import timezone

from .models import AttemptStatus, CorrectionPolicy, QuestionKind
from .services import start_blocker


def corrections_visible(attempt):
    if attempt.status != AttemptStatus.GRADED:
        return False
    policy = attempt.assessment.correction_policy
    return policy == CorrectionPolicy.AFTER_SUBMIT or (policy == CorrectionPolicy.AFTER_PASS and bool(attempt.passed))


def _question_payload(question, answer, staff, show_corrections, graded):
    show_truth = staff or show_corrections
    data = {
        "id": question.pk, "kind": question.kind, "prompt": question.prompt,
        "points": question.points, "order": question.order,
        "choices": [
            {"id": c.pk, "text": c.text, **({"is_correct": c.is_correct} if show_truth else {})}
            for c in question.choices.all()
        ],
        "answer": None,
    }
    if answer is not None:
        data["answer"] = {
            "choices": [c.pk for c in answer.selected_choices.all()],
            "text": answer.text,
            "file": {"answer_id": answer.pk, "original_name": answer.original_name} if answer.file else None,
        }
    if graded or staff:
        data["points_awarded"] = answer.points if answer is not None else None
        data["is_correct"] = answer.is_correct if answer is not None else None
        data["feedback"] = answer.feedback if answer is not None else ""
    if show_truth:
        data["explanation"] = question.explanation
        if question.kind == QuestionKind.TEXT:
            data["accepted_answers"] = question.accepted_answers
    return data


def attempt_payload(attempt, staff=False):
    assessment = attempt.assessment
    answers = {a.question_id: a for a in attempt.answers.prefetch_related("selected_choices")}
    graded = attempt.status == AttemptStatus.GRADED
    show = corrections_visible(attempt)
    remaining = None
    if attempt.status == AttemptStatus.IN_PROGRESS and attempt.deadline:
        remaining = max(0, int((attempt.deadline - timezone.now()).total_seconds()))
    data = {
        "id": attempt.pk,
        "assessment": {"id": assessment.pk, "title": assessment.title, "kind": assessment.kind, "pass_score": assessment.pass_score},
        "number": attempt.number, "status": attempt.status,
        "started_at": attempt.started_at, "deadline": attempt.deadline, "seconds_remaining": remaining,
        "submitted_at": attempt.submitted_at, "total_points": attempt.total_points,
        "questions": [
            _question_payload(q, answers.get(q.pk), staff, show, graded)
            for q in assessment.questions.prefetch_related("choices")
        ],
    }
    if graded or staff:
        data.update(score=attempt.score, score_percent=attempt.score_percent, passed=attempt.passed, graded_at=attempt.graded_at)
    if graded:
        data["feedback"] = attempt.feedback
    if staff:
        data["feedback"] = attempt.feedback
        data["student"] = {"id": attempt.user_id, "name": attempt.user.full_name}
    data["corrections_visible"] = show or staff
    return data


def assessment_info(user, assessment):
    from .models import Attempt

    attempts = list(Attempt.objects.filter(user=user, assessment=assessment))
    best = max((a.score_percent for a in attempts if a.score_percent is not None), default=None)
    current = next((a for a in attempts if a.status == AttemptStatus.IN_PROGRESS), None)
    blocker = None if current else start_blocker(user, assessment)
    total = sum(q.points for q in assessment.questions.all())
    return {
        "id": assessment.pk, "course_id": assessment.course_id, "module_id": assessment.module_id,
        "kind": assessment.kind, "title": assessment.title, "instructions": assessment.instructions,
        "time_limit_minutes": assessment.time_limit_minutes, "pass_score": assessment.pass_score,
        "max_attempts": assessment.max_attempts, "retake_delay_hours": assessment.retake_delay_hours,
        "is_required": assessment.is_required, "is_free": assessment.is_free,
        "correction_policy": assessment.correction_policy,
        "questions_count": assessment.questions.count(), "total_points": total,
        "attempts_used": len(attempts), "best_percent": best,
        "passed": any(a.passed for a in attempts),
        "in_progress_attempt_id": current.pk if current else None,
        "pending_grading": any(a.status == AttemptStatus.SUBMITTED for a in attempts),
        "can_start": blocker is None,
        "blocked_reason": blocker,
    }
