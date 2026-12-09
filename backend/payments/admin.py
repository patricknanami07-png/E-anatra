from django.contrib import admin, messages
from django.http import HttpResponseRedirect
from django.urls import path, reverse
from django.utils.html import format_html
from rest_framework.exceptions import ValidationError

from .files import make_proof_token
from .models import PaymentMethod, Plan, Subscription, Transaction, TransactionStatus
from .services import confirm_transaction, refuse_transaction


@admin.register(PaymentMethod)
class PaymentMethodAdmin(admin.ModelAdmin):
    list_display = ("name", "kind", "beneficiary_name", "account_number", "is_active", "order")
    list_editable = ("is_active", "order")


@admin.register(Plan)
class PlanAdmin(admin.ModelAdmin):
    list_display = ("name", "price", "currency", "duration_days", "is_active")
    filter_horizontal = ("schools",)


@admin.register(Subscription)
class SubscriptionAdmin(admin.ModelAdmin):
    list_display = ("user", "plan", "status", "ends_at")
    list_filter = ("status", "plan")
    search_fields = ("user__email",)


def _text(exc):
    detail = getattr(exc, "detail", exc)
    return " ".join(str(v) for v in (detail.values() if isinstance(detail, dict) else [detail]))


@admin.register(Transaction)
class TransactionAdmin(admin.ModelAdmin):
    """Validation des paiements : sélectionner les lignes puis « Confirmer » (active l'accès) ou « Refuser »."""

    list_display = ("id", "created_at", "user", "target", "amount", "currency", "method_name", "reference", "status", "proof_link")
    list_filter = ("status", "method")
    search_fields = ("reference", "user__email", "payer_phone", "payer_name")
    actions = ["confirm_selected", "refuse_selected"]
    ordering = ("status", "-created_at")

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    @admin.display(description="Achat")
    def target(self, obj):
        return obj.target_label

    @admin.display(description="Preuve")
    def proof_link(self, obj):
        if not obj.proof:
            return "—"
        return format_html('<a href="{}" target="_blank">Voir</a>', reverse("admin:payments_transaction_proof", args=[obj.pk]))

    def get_urls(self):
        custom = [path("<int:pk>/proof/", self.admin_site.admin_view(self.proof_view), name="payments_transaction_proof")]
        return custom + super().get_urls()

    def proof_view(self, request, pk):
        tx = Transaction.objects.get(pk=pk)
        return HttpResponseRedirect(f"/api/proof-files/{make_proof_token(tx, request.user)}/")

    @admin.action(description="✔ Confirmer les paiements sélectionnés (active l'accès)")
    def confirm_selected(self, request, queryset):
        done = 0
        for tx in queryset.filter(status=TransactionStatus.PENDING):
            try:
                confirm_transaction(tx, actor=request.user, request=request)
                done += 1
            except ValidationError as exc:
                self.message_user(request, f"Paiement #{tx.pk} : {_text(exc)}", level=messages.ERROR)
        self.message_user(request, f"{done} paiement(s) confirmé(s).")

    @admin.action(description="✖ Refuser les paiements sélectionnés")
    def refuse_selected(self, request, queryset):
        done = 0
        for tx in queryset.filter(status=TransactionStatus.PENDING):
            try:
                refuse_transaction(tx, request.user, "Paiement non retrouvé ou montant incorrect.")
                done += 1
            except ValidationError as exc:
                self.message_user(request, f"Paiement #{tx.pk} : {_text(exc)}", level=messages.ERROR)
        self.message_user(request, f"{done} paiement(s) refusé(s).")
