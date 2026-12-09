from django.contrib import admin

from .models import Certificate


@admin.register(Certificate)
class CertificateAdmin(admin.ModelAdmin):
    list_display = ("identifier", "student_name", "course_title", "status", "issued_at")
    search_fields = ("identifier", "student_name")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


from .models import CertificateCriteria, CertificateTemplate  # noqa: E402


@admin.register(CertificateTemplate)
class CertificateTemplateAdmin(admin.ModelAdmin):
    list_display = ("name", "title", "is_default")


@admin.register(CertificateCriteria)
class CertificateCriteriaAdmin(admin.ModelAdmin):
    list_display = ("course", "is_enabled", "min_average_percent", "final_exam")
    filter_horizontal = ("required_modules",)
