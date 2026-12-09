import mimetypes
import os
from urllib.parse import quote

from django.conf import settings
from django.core import signing
from django.http import FileResponse, HttpResponse, HttpResponseForbidden
from django.views.decorators.http import require_http_methods
from rest_framework.exceptions import ValidationError

from accounts.models import User
from courses.services import is_admin
from courses.uploads import validate_upload

from .models import Transaction

PROOF_SALT = "payment-proof"
PROOF_MAX_BYTES = 5 * 1024 * 1024


def check_proof(upload):
    """Preuve de paiement : capture d'écran (image) ou PDF, 5 Mo maximum, signature réelle vérifiée."""
    ext = os.path.splitext(upload.name)[1].lower()
    kind = "PDF" if ext == ".pdf" else "IMAGE" if ext in {".jpg", ".jpeg", ".png", ".webp"} else None
    if kind is None:
        raise ValidationError({"proof": "Format non autorisé : envoyez une image (JPG, PNG, WEBP) ou un PDF."})
    if upload.size > PROOF_MAX_BYTES:
        raise ValidationError({"proof": "Fichier trop volumineux (5 Mo maximum)."})
    try:
        validate_upload(kind, upload)
    except ValidationError as exc:
        raise ValidationError({"proof": exc.detail.get("file", exc.detail) if isinstance(exc.detail, dict) else exc.detail})


def can_read_proof(user, transaction):
    return transaction.user_id == user.pk or is_admin(user)


def make_proof_token(transaction, user):
    return signing.dumps({"t": transaction.pk, "u": user.pk}, salt=PROOF_SALT)


@require_http_methods(["GET", "HEAD"])
def proof_file(request, token):
    try:
        data = signing.loads(token, salt=PROOF_SALT, max_age=3600)
    except signing.BadSignature:
        return HttpResponseForbidden("Lien invalide ou expiré.")
    transaction = Transaction.objects.filter(pk=data.get("t")).first()
    user = User.objects.filter(pk=data.get("u"), is_active=True).first()
    if transaction is None or user is None or not transaction.proof or not can_read_proof(user, transaction):
        return HttpResponseForbidden("Accès refusé.")
    name = transaction.proof.name
    content_type = mimetypes.guess_type(transaction.proof_original_name or name)[0] or "application/octet-stream"
    if settings.USE_X_ACCEL:
        response = HttpResponse(content_type=content_type)
        response["X-Accel-Redirect"] = "/protected/" + quote(name)
    else:
        response = FileResponse(transaction.proof.open("rb"), content_type=content_type)
    response["Content-Disposition"] = f"inline; filename*=UTF-8''{quote(transaction.proof_original_name or os.path.basename(name))}"
    response["Cache-Control"] = "private, no-store"
    return response
