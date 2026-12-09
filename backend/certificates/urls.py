from django.urls import include, path
from rest_framework.routers import SimpleRouter

from . import views

admin_router = SimpleRouter()
admin_router.register("certificate-templates", views.AdminTemplateViewSet, basename="admin-certificate-template")
admin_router.register("certificate-criteria", views.AdminCriteriaViewSet, basename="admin-certificate-criteria")
admin_router.register("certificates", views.AdminCertificateViewSet, basename="admin-certificate")

urlpatterns = [
    path("certificates/verify/<str:identifier>/", views.VerifyCertificateView.as_view(), name="certificate-verify"),
    path("certificates/mine/", views.MyCertificatesView.as_view(), name="certificates-mine"),
    path("certificates/eligibility/<slug:slug>/", views.EligibilityView.as_view(), name="certificate-eligibility"),
    path("certificates/claim/<slug:slug>/", views.ClaimView.as_view(), name="certificate-claim"),
    path("certificates/<str:identifier>/pdf/", views.CertificatePdfView.as_view(), name="certificate-pdf"),
    path("admin/", include(admin_router.urls)),
]
