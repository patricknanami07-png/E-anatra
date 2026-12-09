import os

from django.contrib import admin
from django.utils import timezone

from accounts.models import Role

from .models import Category, Chapter, Course, CourseAccessGrant, CourseStatus, Lesson, LessonResource, Module, School


@admin.register(School)
class SchoolAdmin(admin.ModelAdmin):
    list_display = ("name", "order", "is_active")
    prepopulated_fields = {"slug": ("name",)}


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "school", "order")
    list_filter = ("school",)
    prepopulated_fields = {"slug": ("name",)}


class ModuleInline(admin.TabularInline):
    model = Module
    extra = 0
    fields = ("title", "order", "is_free_preview")
    show_change_link = True


@admin.register(Course)
class CourseAdmin(admin.ModelAdmin):
    """Création des formations : Formation → Modules → (clic) Chapitres → (clic) Leçons → Ressources."""

    list_display = ("title", "category", "instructor", "status", "is_premium", "price", "created_at")
    list_filter = ("status", "is_premium", "category__school")
    search_fields = ("title",)
    prepopulated_fields = {"slug": ("title",)}
    inlines = [ModuleInline]
    actions = ["publish", "unpublish"]
    fieldsets = (
        ("Identité", {"fields": ("title", "slug", "category", "instructor", "cover", "language", "level", "duration_minutes")}),
        ("Présentation", {"fields": ("summary", "description", "objectives", "prerequisites", "skills", "success_criteria")}),
        ("Accès et prix", {"fields": ("is_premium", "price", "currency")}),
        ("Publication", {"fields": ("status", "review_note")}),
    )

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "instructor":
            from accounts.models import User

            kwargs["queryset"] = User.objects.filter(role__in=(Role.FORMATEUR, Role.ADMIN, Role.SUPER_ADMIN), is_active=True)
        return super().formfield_for_foreignkey(db_field, request, **kwargs)

    def save_model(self, request, obj, form, change):
        if obj.status == CourseStatus.PUBLISHED and obj.published_at is None:
            obj.published_at = timezone.now()
        super().save_model(request, obj, form, change)

    @admin.action(description="Publier les formations sélectionnées")
    def publish(self, request, queryset):
        count = queryset.update(status=CourseStatus.PUBLISHED, published_at=timezone.now(), review_note="")
        self.message_user(request, f"{count} formation(s) publiée(s).")

    @admin.action(description="Dépublier les formations sélectionnées")
    def unpublish(self, request, queryset):
        self.message_user(request, f"{queryset.update(status=CourseStatus.UNPUBLISHED)} formation(s) dépubliée(s).")


class ChapterInline(admin.TabularInline):
    model = Chapter
    extra = 0
    fields = ("title", "order")
    show_change_link = True


@admin.register(Module)
class ModuleAdmin(admin.ModelAdmin):
    list_display = ("title", "course", "order", "is_free_preview")
    list_filter = ("course",)
    inlines = [ChapterInline]


class LessonInline(admin.TabularInline):
    model = Lesson
    extra = 0
    fields = ("title", "lesson_type", "duration_minutes", "order", "is_free")
    show_change_link = True


@admin.register(Chapter)
class ChapterAdmin(admin.ModelAdmin):
    list_display = ("title", "module", "order")
    list_filter = ("module__course",)
    inlines = [LessonInline]


class ResourceInline(admin.TabularInline):
    model = LessonResource
    extra = 1
    fields = ("kind", "title", "file", "is_downloadable", "order", "original_name", "size_bytes")
    readonly_fields = ("original_name", "size_bytes")


@admin.register(Lesson)
class LessonAdmin(admin.ModelAdmin):
    list_display = ("title", "chapter", "lesson_type", "is_free", "order")
    list_filter = ("lesson_type", "is_free", "chapter__module__course")
    search_fields = ("title",)
    inlines = [ResourceInline]

    def save_formset(self, request, form, formset, change):
        instances = formset.save(commit=False)
        for obj in instances:
            if isinstance(obj, LessonResource) and obj.file:
                obj.original_name = obj.original_name or os.path.basename(obj.file.name)[:255]
                try:
                    obj.size_bytes = obj.file.size
                except Exception:  # fichier pas encore enregistré
                    pass
            obj.save()
        for obj in formset.deleted_objects:
            obj.delete()
        formset.save_m2m()


@admin.register(CourseAccessGrant)
class CourseAccessGrantAdmin(admin.ModelAdmin):
    list_display = ("user", "course", "reason", "expires_at", "revoked_at")
    search_fields = ("user__email", "course__title")
