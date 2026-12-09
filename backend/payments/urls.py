from django.urls import include, path
from rest_framework.routers import SimpleRouter

from . import admin_views, views
from .files import proof_file

me_router = SimpleRouter()
me_router.register("transactions", views.MyTransactionViewSet, basename="payment-transaction")

admin_router = SimpleRouter()
admin_router.register("payment-methods", admin_views.AdminPaymentMethodViewSet, basename="admin-payment-method")
admin_router.register("plans", admin_views.AdminPlanViewSet, basename="admin-plan")
admin_router.register("transactions", admin_views.AdminTransactionViewSet, basename="admin-transaction")
admin_router.register("subscriptions", admin_views.AdminSubscriptionViewSet, basename="admin-subscription")

urlpatterns = [
    path("payments/methods/", views.PaymentMethodListView.as_view(), name="payment-methods"),
    path("payments/plans/", views.PlanListView.as_view(), name="payment-plans"),
    path("payments/subscriptions/", views.MySubscriptionsView.as_view(), name="payment-subscriptions"),
    path("payments/webhooks/<str:code>/", views.WebhookView.as_view(), name="payment-webhook"),
    path("payments/", include(me_router.urls)),
    path("proof-files/<str:token>/", proof_file, name="proof-file"),
    path("admin/payments/summary/", admin_views.PaymentSummaryView.as_view(), name="admin-payment-summary"),
    path("admin/", include(admin_router.urls)),
]
