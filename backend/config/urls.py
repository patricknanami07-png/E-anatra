import re
from functools import lru_cache

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.http import Http404, HttpResponse
from django.urls import include, path, re_path
from django.views.static import serve as serve_static

from .health import health


@lru_cache(maxsize=1)
def _index_html():
    index = settings.FRONTEND_DIST / "index.html"
    return index.read_bytes() if index.exists() else None


def spa(request, path=""):
    """Toute adresse du site (ex. /formations/mon-cours) renvoie l'application React ; le routeur côté navigateur fait le reste."""
    content = _index_html()
    if content is None:
        raise Http404("Frontend non compilé.")
    return HttpResponse(content, content_type="text/html; charset=utf-8")


_VIDEO_NAME = re.compile(r"^[a-z0-9-]+\.mp4$")


def lesson_video(request, name):
    """Sert les vidéos de leçon avec prise en charge des requêtes Range (nécessaire à Safari/iOS)."""
    if not _VIDEO_NAME.match(name):
        raise Http404()
    file = settings.FRONTEND_DIST / "videos" / name
    if not file.is_file():
        raise Http404()
    data = file.read_bytes()
    size = len(data)
    start, end, status = 0, size - 1, 200
    match = re.match(r"^bytes=(\d*)-(\d*)$", request.headers.get("Range", "").strip())
    if match and (match.group(1) or match.group(2)):
        if match.group(1):
            start = int(match.group(1))
            end = min(int(match.group(2)), size - 1) if match.group(2) else size - 1
        else:  # "bytes=-N" : les N derniers octets
            start = max(0, size - int(match.group(2)))
        if start > end or start >= size:
            response = HttpResponse(status=416)
            response["Content-Range"] = f"bytes */{size}"
            return response
        status = 206
    body = data[start:end + 1]
    response = HttpResponse(body, status=status, content_type="video/mp4")
    response["Accept-Ranges"] = "bytes"
    response["Content-Length"] = str(len(body))
    response["Cache-Control"] = "public, max-age=86400"
    if status == 206:
        response["Content-Range"] = f"bytes {start}-{end}/{size}"
    return response


urlpatterns = [
    path("v/<str:name>", lesson_video),
    path(settings.ADMIN_URL, admin.site.urls),
    path("api/health/", health),
    path("api/auth/", include("accounts.urls")),
    path("api/admin/", include("accounts.admin_urls")),
    path("api/", include("courses.urls")),
    path("api/", include("learning.urls")),
    path("api/", include("payments.urls")),
    path("api/", include("siteconfig.urls")),
    path("api/", include("moderation.urls")),
    path("api/", include("certificates.urls")),
    path("api/", include("community.urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
elif settings.SERVE_MEDIA:
    urlpatterns += [
        re_path(
            r"^media/(?P<path>(?:avatars|courses/covers|payment_methods|site)/.+)$",
            serve_static, {"document_root": settings.MEDIA_ROOT},
        )
    ]

if settings.SERVE_FRONTEND:
    urlpatterns += [re_path(r"^(?!api/|static/|media/|v/|%s)(?P<path>.*)$" % re.escape(settings.ADMIN_URL), spa)]
