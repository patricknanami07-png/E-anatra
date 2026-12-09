import os

from django.conf import settings
from django.core.files.storage import FileSystemStorage


class PrivateStorage(FileSystemStorage):
    """Stockage hors de MEDIA_ROOT : jamais servi directement, uniquement via l'API (permissions)."""

    @property
    def base_location(self):
        return str(settings.PRIVATE_MEDIA_ROOT)

    @property
    def location(self):
        return os.path.abspath(self.base_location)

    def url(self, name):
        raise ValueError("Les fichiers privés ne sont accessibles que via l'API.")


def get_private_storage():
    return PrivateStorage()
