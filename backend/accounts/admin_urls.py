from django.urls import include, path
from rest_framework.routers import SimpleRouter

from .views import AdminUserViewSet, AuditLogListView

router = SimpleRouter()
router.register("users", AdminUserViewSet, basename="admin-user")

urlpatterns = [
    path("audit-logs/", AuditLogListView.as_view(), name="admin-audit-logs"),
    path("", include(router.urls)),
]
