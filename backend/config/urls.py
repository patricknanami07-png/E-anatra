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


urlpatterns = [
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
    urlpatterns += [re_path(r"^(?!api/|static/|media/|%s)(?P<path>.*)$" % re.escape(settings.ADMIN_URL), spa)]
