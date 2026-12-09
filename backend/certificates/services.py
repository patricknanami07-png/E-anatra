from decimal import Decimal

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import Max
from django.utils import timezone

from audit.services import log_action
from courses.services import is_course_staff
from learning.models import Attempt, AttemptStatus
from learning.services import course_progress, notify
from siteconfig.services import site

from .models import Certificate, CertificateCriteria, CertificateStatus, CertificateTemplate
from .pdf import DEFAULT_FOOTER, render_certificate_pdf


def verify_url(identifier):
    return f"{settings.FRONTEND_URL.rstrip('/')}/verifier/{identifier}"


def resolve_template(criteria):
    template = criteria.template or CertificateTemplate.objects.filter(is_default=True).first()
    base = {
        "title": "Certificat de réussite", "subtitle": "Ce certificat est décerné à", "signer_name": "",
        "signer_title": "", "footer": DEFAULT_FOOTER, "color": site().primary_color,
    }
    if template:
        base.update(
            title=template.title, subtitle=template.subtitle, signer_name=template.signer_name,
            signer_title=template.signer_title, footer=template.footer_text or DEFAULT_FOOTER, color=template.primary_color,
        )
    return base


# ============================================================ Critères de réussite
def check_eligibility(user, course):
    """Évalue chaque critère configuré pour la formation. Retourne le détail (pour l'affichage) et le verdict."""
    criteria = CertificateCriteria.objects.filter(course=course, is_enabled=True).first()
    if criteria is None:
        return {"available": False, "eligible": False, "criteria": [], "average_percent": None}
    progress = course_progress(user, course)
    done = {m["id"] for m in progress["modules"] if m["completed"]}

    required = list(criteria.required_modules.values_list("id", flat=True)) or [
        m["id"] for m in progress["modules"] if m["total_lessons"] > 0
    ]
    modules_met = bool(required) and all(mid in done for mid in required)
    checks = [{
        "code": "modules", "label": "Modules obligatoires terminés", "met": modules_met,
        "detail": f"{len([m for m in required if m in done])}/{len(required)}",
    }]
    checks.append({
        "code": "required_assessments", "label": "Exercices et évaluations obligatoires validés",
        "met": progress["required_assessments_pending"] == 0,
        "detail": f"{progress['required_assessments_pending']} restant(s)",
    })

    best = list(
        Attempt.objects.filter(user=user, assessment__course=course, assessment__is_published=True, status=AttemptStatus.GRADED)
        .order_by()
        .values("assessment").annotate(best=Max("score_percent")).values_list("best", flat=True)
    )
    average = (sum(best) / len(best)).quantize(Decimal("0.01")) if best else None
    if criteria.min_average_percent:
        avg_met = average is not None and average >= criteria.min_average_percent
        detail = f"{average if average is not None else 0} % (minimum {criteria.min_average_percent} %)"
    else:
        avg_met, detail = True, "non exigée"
    checks.append({"code": "min_average", "label": "Note minimale obtenue", "met": avg_met, "detail": detail})

    if criteria.final_exam_id:
        passed = Attempt.objects.filter(user=user, assessment_id=criteria.final_exam_id, passed=True).exists()
        checks.append({"code": "final_exam", "label": "Examen final réussi", "met": passed, "detail": criteria.final_exam.title})
    else:
        checks.append({"code": "final_exam", "label": "Examen final réussi", "met": True, "detail": "non exigé"})

    return {
        "available": True, "eligible": all(c["met"] for c in checks), "criteria": checks, "average_percent": average,
        "criteria_id": criteria.pk,
    }


def issue_certificate(user, course, criteria=None, average=None):
    criteria = criteria or CertificateCriteria.objects.get(course=course)
    data = resolve_template(criteria)
    try:
        with transaction.atomic():
            cert = Certificate.objects.create(
                user=user, course=course, student_name=user.full_name, course_title=course.title,
                academy_name=site().academy_name, score_percent=average, template_data=data,
            )
    except IntegrityError:
        return None
    notify(user, "ACHIEVEMENT", "Certificat délivré !", f"Votre certificat « {course.title} » est disponible.", f"/certificats/{cert.identifier}")
    log_action("certificate.issued", None, actor=user, target=cert, metadata={"course_id": course.pk})
    return cert


def try_issue(user, course):
    """Délivre le certificat automatiquement dès que toutes les conditions sont remplies (idempotent)."""
    if is_course_staff(user, course) or Certificate.objects.filter(user=user, course=course).exists():
        return None
    result = check_eligibility(user, course)
    if not result["eligible"]:
        return None
    return issue_certificate(user, course, average=result["average_percent"])


# ============================================================ Révocation
def revoke(cert, admin, reason, request=None):
    from rest_framework.exceptions import ValidationError

    if cert.status == CertificateStatus.REVOKED:
        raise ValidationError({"detail": "Ce certificat est déjà révoqué."})
    cert.status, cert.revoked_at, cert.revoked_by, cert.revoke_reason = CertificateStatus.REVOKED, timezone.now(), admin, reason
    cert.save(update_fields=["status", "revoked_at", "revoked_by", "revoke_reason"])
    notify(cert.user, "ADMIN", "Certificat révoqué", f"Le certificat « {cert.course_title} » a été révoqué.", "/profil/certificats")
    log_action("certificate.revoked", request, actor=admin, target=cert, metadata={"reason": reason})
    return cert


def reinstate(cert, admin, request=None):
    from rest_framework.exceptions import ValidationError

    if cert.status != CertificateStatus.REVOKED:
        raise ValidationError({"detail": "Ce certificat n'est pas révoqué."})
    cert.status, cert.revoked_at, cert.revoked_by, cert.revoke_reason = CertificateStatus.VALID, None, None, ""
    cert.save(update_fields=["status", "revoked_at", "revoked_by", "revoke_reason"])
    log_action("certificate.reinstated", request, actor=admin, target=cert)
    return cert


# ============================================================ PDF
def certificate_pdf(cert):
    template = cert.template_data or {}
    config = site()
    logo_bytes = None
    if config.logo:
        try:
            with config.logo.open("rb") as handle:
                logo_bytes = handle.read()
        except Exception:
            logo_bytes = None
    return render_certificate_pdf({
        "academy_name": cert.academy_name,
        "title": template.get("title", "Certificat de réussite"),
        "subtitle": template.get("subtitle", "Ce certificat est décerné à"),
        "student_name": cert.student_name,
        "course_title": cert.course_title,
        "issued_at": timezone.localtime(cert.issued_at).strftime("%d/%m/%Y"),
        "identifier": cert.identifier,
        "verify_url": verify_url(cert.identifier),
        "signer_name": template.get("signer_name", ""),
        "signer_title": template.get("signer_title", ""),
        "footer": template.get("footer") or DEFAULT_FOOTER,
        "color": template.get("color", "#1d4ed8"),
        "score_percent": cert.score_percent,
        "logo_bytes": logo_bytes,
    })
