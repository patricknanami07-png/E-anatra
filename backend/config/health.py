from django.db import connection
from django.http import JsonResponse


def health(request):
    """Vérifie que l'application et la base de données répondent."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
        return JsonResponse({"status": "ok"})
    except Exception:
        return JsonResponse({"status": "error"}, status=503)
