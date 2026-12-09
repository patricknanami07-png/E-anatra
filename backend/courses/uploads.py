import os

from PIL import Image
from rest_framework import serializers

MB = 1024 * 1024
LIMITS = {"VIDEO": 500 * MB, "PDF": 50 * MB, "IMAGE": 5 * MB, "DOCUMENT": 50 * MB}
ALLOWED_EXT = {
    "VIDEO": {".mp4", ".webm"},
    "PDF": {".pdf"},
    "IMAGE": {".jpg", ".jpeg", ".png", ".webp"},
    "DOCUMENT": {".docx", ".xlsx", ".pptx", ".csv", ".txt", ".zip"},
}
ZIP_BASED = {".docx", ".xlsx", ".pptx", ".zip"}


def validate_upload(kind, upload):
    """Vérifie extension, taille et signature réelle du fichier (pas seulement son nom)."""
    ext = os.path.splitext(upload.name)[1].lower()
    if ext not in ALLOWED_EXT.get(kind, set()):
        allowed = ", ".join(sorted(ALLOWED_EXT.get(kind, set())))
        raise serializers.ValidationError({"file": f"Extension non autorisée pour ce type ({allowed})."})
    if upload.size > LIMITS[kind]:
        raise serializers.ValidationError({"file": f"Fichier trop volumineux (max {LIMITS[kind] // MB} Mo)."})

    upload.seek(0)
    head = upload.read(16)
    upload.seek(0)
    ok = True
    if kind == "PDF":
        ok = head.startswith(b"%PDF")
    elif kind == "VIDEO":
        ok = (ext == ".mp4" and head[4:8] == b"ftyp") or (ext == ".webm" and head.startswith(b"\x1a\x45\xdf\xa3"))
    elif kind == "IMAGE":
        try:
            Image.open(upload).verify()
        except Exception:
            ok = False
        upload.seek(0)
    elif kind == "DOCUMENT":
        if ext in ZIP_BASED:
            ok = head.startswith(b"PK\x03\x04")
        else:
            ok = b"\x00" not in head
    if not ok:
        raise serializers.ValidationError({"file": "Le contenu du fichier ne correspond pas à son type."})
