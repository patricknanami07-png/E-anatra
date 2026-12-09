import mimetypes
import os
from urllib.parse import quote

from django.conf import settings
from django.core import signing
from django.http import FileResponse, HttpResponse, HttpResponseForbidden
from django.views.decorators.http import require_http_methods

from accounts.models import User
from courses.services import is_course_staff
from courses.uploads import validate_upload

from .models import Answer

ANSWER_SALT = "answer-file"
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp"}


def upload_kind(filename):
    """Détermine le type de contrôle à appliquer à un fichier d'étudiant (sinon None = refusé)."""
    ext = os.path.splitext(filename)[1].lower()
    if ext == ".pdf":
        return "PDF"
    if ext in IMAGE_EXT:
        return "IMAGE"
    if ext in {".docx", ".xlsx", ".pptx", ".csv", ".txt", ".zip"}:
        return "DOCUMENT"
    return None


def check_student_upload(upload):
    kind = upload_kind(upload.name)
    if kind is None:
        from rest_framework.exceptions import ValidationError

        raise ValidationError({"file": "Type de fichier non autorisé (PDF, image, Word, Excel, PowerPoint, CSV, TXT ou ZIP)."})
    validate_upload(kind, upload)


def can_read_answer_file(user, answer):
    course = answer.attempt.assessment.course
    return answer.attempt.user_id == user.pk or is_course_staff(user, course)


def make_answer_token(answer, user):
    return signing.dumps({"a": answer.pk, "u": user.pk}, salt=ANSWER_SALT)


@require_http_methods(["GET", "HEAD"])
def answer_file(request, token):
    try:
        data = signing.loads(token, salt=ANSWER_SALT, max_age=settings.FILE_LINK_MAX_AGE)
    except signing.BadSignature:
        return HttpResponseForbidden("Lien invalide ou expiré.")
    answer = (
        Answer.objects.select_related("attempt__assessment__course", "attempt__user").filter(pk=data.get("a")).first()
    )
    user = User.objects.filter(pk=data.get("u"), is_active=True).first()
    if answer is None or user is None or not answer.file or not can_read_answer_file(user, answer):
        return HttpResponseForbidden("Accès refusé.")
    name = answer.file.name
    content_type = mimetypes.guess_type(answer.original_name or name)[0] or "application/octet-stream"
    filename = answer.original_name or os.path.basename(name)
    if settings.USE_X_ACCEL:
        response = HttpResponse(content_type=content_type)
        response["X-Accel-Redirect"] = "/protected/" + quote(name)
    else:
        response = FileResponse(answer.file.open("rb"), content_type=content_type)
    response["Content-Disposition"] = f"attachment; filename*=UTF-8''{quote(filename)}"
    response["Cache-Control"] = "private, no-store"
    return response
