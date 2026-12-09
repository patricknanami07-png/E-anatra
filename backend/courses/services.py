from django.db.models import Q
from django.utils import timezone
from django.utils.text import slugify
from rest_framework.exceptions import PermissionDenied

from accounts.models import ADMIN_ROLES

from .models import Course, CourseAccessGrant, CourseStatus, Enrollment, Lesson


def is_admin(user):
    return bool(user and user.is_authenticated and user.role in ADMIN_ROLES)


def unique_slug(model, text, **scope):
    base = slugify(text)[:200] or "element"
    slug, i = base, 2
    while model.objects.filter(slug=slug, **scope).exists():
        slug = f"{base}-{i}"
        i += 1
    return slug


def courses_for(actor):
    qs = Course.objects.all()
    return qs if is_admin(actor) else qs.filter(instructor=actor)


def assert_course_editable(actor, course):
    if not is_admin(actor) and course.status == CourseStatus.PENDING_REVIEW:
        raise PermissionDenied("Cette formation est en cours de validation : modification impossible.")


def course_has_content(course):
    return Lesson.objects.filter(chapter__module__course=course).exists()


# ------------------------------------------------------------------ Droits d'accès (backend)
def is_course_staff(user, course):
    return bool(user and user.is_authenticated and (is_admin(user) or course.instructor_id == user.pk))


def has_active_grant(user, course):
    now = timezone.now()
    granted = (
        CourseAccessGrant.objects.filter(user=user, course=course, revoked_at__isnull=True)
        .filter(Q(expires_at__isnull=True) | Q(expires_at__gt=now))
        .exists()
    )
    if granted:
        return True
    from payments.services import has_subscription_access

    return has_subscription_access(user, course)


def has_full_access(user, course):
    """Accès à tout le contenu : équipe pédagogique, ou inscrit (gratuit) / accès Premium actif."""
    if not user or not user.is_authenticated:
        return False
    if is_course_staff(user, course):
        return True
    if courses_blocked(user) or course.status != CourseStatus.PUBLISHED:
        return False
    if course.is_premium:
        return has_active_grant(user, course)
    return Enrollment.objects.filter(user=user, course=course).exists()


def can_access_lesson(user, lesson):
    if not user or not user.is_authenticated:
        return False
    module = lesson.chapter.module
    course = module.course
    if is_course_staff(user, course):
        return True
    if courses_blocked(user) or course.status != CourseStatus.PUBLISHED:
        return False
    if lesson.is_free or module.is_free_preview:
        return True
    return has_full_access(user, course)


def courses_blocked(user):
    """Sanction « accès aux formations » (ou compte entier) en cours."""
    from moderation.services import active_restriction

    return active_restriction(user, "COURSES") is not None


def access_denied_payload(user, lesson):
    from moderation.services import active_restriction, restriction_payload

    sanction = active_restriction(user, "COURSES")
    if sanction is not None:
        return restriction_payload(sanction)
    course = lesson.chapter.module.course
    if course.is_premium:
        return {"detail": "Cette leçon est réservée aux abonnés Premium.", "code": "premium_required"}
    return {"detail": "Inscrivez-vous à la formation pour accéder à cette leçon.", "code": "enrollment_required"}
