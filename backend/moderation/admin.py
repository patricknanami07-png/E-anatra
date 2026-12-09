from django.contrib import admin

from .models import Sanction


@admin.register(Sanction)
class SanctionAdmin(admin.ModelAdmin):
    """Lecture seule : les sanctions se gèrent via l'API (confirmation, notification, journal d'audit)."""

    list_display = ("user", "level", "scope", "reason", "created_at", "lifted_at")
    list_filter = ("level", "scope")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
