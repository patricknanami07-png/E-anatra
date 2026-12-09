from django.urls import include, path
from rest_framework.routers import SimpleRouter

from . import views

admin_router = SimpleRouter()
admin_router.register("faq", views.AdminFaqViewSet, basename="admin-faq")
admin_router.register("testimonials", views.AdminTestimonialViewSet, basename="admin-testimonial")
admin_router.register("contact-messages", views.AdminContactMessageViewSet, basename="admin-contact-message")

urlpatterns = [
    path("public/settings/", views.PublicSettingsView.as_view(), name="public-settings"),
    path("public/legal/", views.PublicLegalView.as_view(), name="public-legal"),
    path("public/faq/", views.PublicFaqView.as_view(), name="public-faq"),
    path("public/testimonials/", views.PublicTestimonialView.as_view(), name="public-testimonials"),
    path("public/contact/", views.ContactView.as_view(), name="public-contact"),
    path("admin/settings/", views.AdminSettingsView.as_view(), name="admin-settings"),
    path("admin/dashboard/", views.AdminDashboardView.as_view(), name="admin-dashboard"),
    path("admin/", include(admin_router.urls)),
]
