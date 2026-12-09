from django.urls import include, path
from rest_framework.routers import SimpleRouter

from . import views

admin_router = SimpleRouter()
admin_router.register("sanctions", views.AdminSanctionViewSet, basename="admin-sanction")
admin_router.register("students", views.AdminStudentViewSet, basename="admin-student")

urlpatterns = [
    path("me/restrictions/", views.MyRestrictionsView.as_view(), name="me-restrictions"),
    path("me/sanctions/", views.MySanctionsView.as_view(), name="me-sanctions"),
    path("admin/", include(admin_router.urls)),
]
