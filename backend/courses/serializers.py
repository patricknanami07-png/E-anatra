import os

from rest_framework import serializers

from accounts.models import Role, User

from .models import (
    Category,
    Chapter,
    Course,
    CourseAccessGrant,
    Lesson,
    LessonResource,
    Module,
    School,
)
from .services import (
    assert_course_editable,
    courses_for,
    is_admin,
    unique_slug,
)
from .uploads import validate_upload


# ============================================================ Catalogue public
class SchoolMiniSerializer(serializers.ModelSerializer):
    class Meta:
        model = School
        fields = ["slug", "name"]


class CategoryMiniSerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ["slug", "name"]


class PublicCategorySerializer(serializers.ModelSerializer):
    courses_count = serializers.IntegerField(source="published_count", read_only=True)

    class Meta:
        model = Category
        fields = ["id", "slug", "name", "description", "courses_count"]


class PublicSchoolSerializer(serializers.ModelSerializer):
    categories = PublicCategorySerializer(many=True, read_only=True)

    class Meta:
        model = School
        fields = ["id", "slug", "name", "description", "disclaimer", "icon", "categories"]


class PublicInstructorSerializer(serializers.ModelSerializer):
    full_name = serializers.CharField(read_only=True)
    courses_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = User
        fields = ["id", "full_name", "bio", "avatar", "courses_count"]


class InstructorMiniSerializer(serializers.ModelSerializer):
    full_name = serializers.CharField(read_only=True)

    class Meta:
        model = User
        fields = ["id", "full_name", "avatar"]


class LessonTreeSerializer(serializers.ModelSerializer):
    accessible = serializers.SerializerMethodField()

    class Meta:
        model = Lesson
        fields = ["id", "title", "lesson_type", "duration_minutes", "is_free", "order", "accessible"]

    def get_accessible(self, obj):
        return bool(self.context.get("full_access") or obj.is_free or obj.chapter.module.is_free_preview)


class ChapterTreeSerializer(serializers.ModelSerializer):
    lessons = LessonTreeSerializer(many=True, read_only=True)

    class Meta:
        model = Chapter
        fields = ["id", "title", "order", "lessons"]


class ModuleTreeSerializer(serializers.ModelSerializer):
    chapters = ChapterTreeSerializer(many=True, read_only=True)

    class Meta:
        model = Module
        fields = ["id", "title", "description", "order", "is_free_preview", "chapters"]


class CatalogCourseListSerializer(serializers.ModelSerializer):
    school = serializers.SerializerMethodField()
    category = CategoryMiniSerializer(read_only=True)
    instructor = InstructorMiniSerializer(read_only=True)
    lessons_count = serializers.IntegerField(read_only=True)
    is_enrolled = serializers.SerializerMethodField()
    is_favorite = serializers.SerializerMethodField()

    class Meta:
        model = Course
        fields = [
            "id", "slug", "title", "summary", "cover", "level", "duration_minutes", "language",
            "is_premium", "price", "currency", "school", "category", "instructor",
            "lessons_count", "is_enrolled", "is_favorite",
        ]

    def get_school(self, obj):
        return SchoolMiniSerializer(obj.category.school).data

    def get_is_enrolled(self, obj):
        return obj.pk in self.context.get("enrolled_ids", ())

    def get_is_favorite(self, obj):
        return obj.pk in self.context.get("favorite_ids", ())


class CatalogCourseDetailSerializer(CatalogCourseListSerializer):
    modules = ModuleTreeSerializer(many=True, read_only=True)
    has_full_access = serializers.SerializerMethodField()
    disclaimer = serializers.SerializerMethodField()

    class Meta(CatalogCourseListSerializer.Meta):
        fields = CatalogCourseListSerializer.Meta.fields + [
            "description", "objectives", "prerequisites", "skills", "success_criteria",
            "published_at", "has_full_access", "disclaimer", "modules",
        ]

    def get_has_full_access(self, obj):
        return bool(self.context.get("full_access"))

    def get_disclaimer(self, obj):
        return obj.category.school.disclaimer


# ============================================================ Apprentissage
class ResourceInfoSerializer(serializers.ModelSerializer):
    class Meta:
        model = LessonResource
        fields = ["id", "kind", "title", "original_name", "size_bytes", "is_downloadable", "order"]


class LessonDetailSerializer(serializers.ModelSerializer):
    resources = ResourceInfoSerializer(many=True, read_only=True)
    course = serializers.SerializerMethodField()

    class Meta:
        model = Lesson
        fields = ["id", "title", "lesson_type", "content", "duration_minutes", "order", "is_free", "course", "resources"]

    def get_course(self, obj):
        course = obj.chapter.module.course
        return {"id": course.pk, "slug": course.slug, "title": course.title}


# ============================================================ Studio (formateur + admin)
class StudioCourseSerializer(serializers.ModelSerializer):
    lessons_count = serializers.IntegerField(read_only=True)
    enrollments_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = Course
        fields = [
            "id", "slug", "title", "category", "instructor", "summary", "description", "objectives",
            "prerequisites", "skills", "success_criteria", "level", "duration_minutes", "language",
            "cover", "is_premium", "price", "currency", "status", "review_note",
            "created_at", "updated_at", "published_at", "lessons_count", "enrollments_count",
        ]
        read_only_fields = ["id", "slug", "status", "review_note", "created_at", "updated_at", "published_at"]

    def get_fields(self):
        fields = super().get_fields()
        actor = self.context["request"].user
        fields["instructor"].queryset = User.objects.filter(role=Role.FORMATEUR, is_active=True)
        fields["instructor"].required = False
        if not is_admin(actor):
            # Tarifs, statut Premium et attribution : réservés à l'administration.
            for name in ("instructor", "is_premium", "price", "currency"):
                fields[name].read_only = True
        return fields

    def validate_price(self, value):
        if value < 0:
            raise serializers.ValidationError("Le prix ne peut pas être négatif.")
        return value

    def validate(self, attrs):
        actor = self.context["request"].user
        if self.instance is not None:
            assert_course_editable(actor, self.instance)
        elif is_admin(actor) and "instructor" not in attrs:
            raise serializers.ValidationError({"instructor": "Obligatoire pour un administrateur."})
        return attrs

    def create(self, validated_data):
        validated_data["slug"] = unique_slug(Course, validated_data["title"])
        return super().create(validated_data)


class StudioCourseDetailSerializer(StudioCourseSerializer):
    modules = ModuleTreeSerializer(many=True, read_only=True)

    class Meta(StudioCourseSerializer.Meta):
        fields = StudioCourseSerializer.Meta.fields + ["modules"]


class StudioModuleSerializer(serializers.ModelSerializer):
    class Meta:
        model = Module
        fields = ["id", "course", "title", "description", "order", "is_free_preview"]

    def get_fields(self):
        fields = super().get_fields()
        actor = self.context["request"].user
        fields["course"].queryset = courses_for(actor)
        if not is_admin(actor):
            fields["is_free_preview"].read_only = True
        return fields

    def validate(self, attrs):
        actor = self.context["request"].user
        if self.instance is None:
            assert_course_editable(actor, attrs["course"])
        else:
            if "course" in attrs and attrs["course"] != self.instance.course:
                raise serializers.ValidationError({"course": "Le module ne peut pas changer de formation."})
            assert_course_editable(actor, self.instance.course)
        return attrs


class StudioChapterSerializer(serializers.ModelSerializer):
    class Meta:
        model = Chapter
        fields = ["id", "module", "title", "order"]

    def get_fields(self):
        fields = super().get_fields()
        actor = self.context["request"].user
        fields["module"].queryset = Module.objects.filter(course__in=courses_for(actor))
        return fields

    def validate(self, attrs):
        actor = self.context["request"].user
        if self.instance is None:
            assert_course_editable(actor, attrs["module"].course)
        else:
            if "module" in attrs and attrs["module"] != self.instance.module:
                raise serializers.ValidationError({"module": "Le chapitre ne peut pas changer de module."})
            assert_course_editable(actor, self.instance.module.course)
        return attrs


class StudioLessonSerializer(serializers.ModelSerializer):
    class Meta:
        model = Lesson
        fields = ["id", "chapter", "title", "lesson_type", "content", "duration_minutes", "order", "is_free"]

    def get_fields(self):
        fields = super().get_fields()
        actor = self.context["request"].user
        fields["chapter"].queryset = Chapter.objects.filter(module__course__in=courses_for(actor))
        if not is_admin(actor):
            fields["is_free"].read_only = True
        return fields

    def validate(self, attrs):
        actor = self.context["request"].user
        if self.instance is None:
            assert_course_editable(actor, attrs["chapter"].module.course)
        else:
            if "chapter" in attrs and attrs["chapter"] != self.instance.chapter:
                raise serializers.ValidationError({"chapter": "La leçon ne peut pas changer de chapitre."})
            assert_course_editable(actor, self.instance.chapter.module.course)
        return attrs


class StudioResourceSerializer(serializers.ModelSerializer):
    file = serializers.FileField(write_only=True, required=False)
    is_downloadable = serializers.BooleanField(required=False, default=True)

    class Meta:
        model = LessonResource
        fields = [
            "id", "lesson", "kind", "title", "file", "original_name", "size_bytes",
            "is_downloadable", "order", "created_at",
        ]
        read_only_fields = ["id", "original_name", "size_bytes", "created_at"]

    def get_fields(self):
        fields = super().get_fields()
        actor = self.context["request"].user
        fields["lesson"].queryset = Lesson.objects.filter(chapter__module__course__in=courses_for(actor))
        return fields

    def validate(self, attrs):
        actor = self.context["request"].user
        if self.instance is None:
            assert_course_editable(actor, attrs["lesson"].chapter.module.course)
            if "file" not in attrs:
                raise serializers.ValidationError({"file": "Ce champ est obligatoire."})
            validate_upload(attrs["kind"], attrs["file"])
        else:
            if "lesson" in attrs and attrs["lesson"] != self.instance.lesson:
                raise serializers.ValidationError({"lesson": "La ressource ne peut pas changer de leçon."})
            if "kind" in attrs and attrs["kind"] != self.instance.kind:
                raise serializers.ValidationError({"kind": "Le type ne peut pas être modifié : supprimez et recréez."})
            assert_course_editable(actor, self.instance.lesson.chapter.module.course)
            if "file" in attrs:
                validate_upload(self.instance.kind, attrs["file"])
        return attrs

    @staticmethod
    def _file_meta(upload):
        return {"original_name": os.path.basename(upload.name)[:255], "size_bytes": upload.size}

    def create(self, validated_data):
        validated_data.update(self._file_meta(validated_data["file"]))
        return super().create(validated_data)

    def update(self, instance, validated_data):
        if "file" in validated_data:
            validated_data.update(self._file_meta(validated_data["file"]))
            if instance.file:
                instance.file.delete(save=False)
        return super().update(instance, validated_data)


# ============================================================ Administration
class AdminSchoolSerializer(serializers.ModelSerializer):
    categories_count = serializers.SerializerMethodField()

    class Meta:
        model = School
        fields = ["id", "name", "slug", "description", "disclaimer", "icon", "order", "is_active", "categories_count"]
        read_only_fields = ["id", "slug"]

    def get_categories_count(self, obj):
        return obj.categories.count()

    def create(self, validated_data):
        validated_data["slug"] = unique_slug(School, validated_data["name"])
        return super().create(validated_data)


class AdminCategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ["id", "school", "name", "slug", "description", "order"]
        read_only_fields = ["id", "slug"]

    def validate(self, attrs):
        if self.instance is not None and "school" in attrs and attrs["school"] != self.instance.school:
            raise serializers.ValidationError({"school": "Une catégorie ne peut pas changer d'école."})
        return attrs

    def create(self, validated_data):
        validated_data["slug"] = unique_slug(Category, validated_data["name"], school=validated_data["school"])
        return super().create(validated_data)


class AccessGrantSerializer(serializers.ModelSerializer):
    is_active = serializers.BooleanField(read_only=True)

    class Meta:
        model = CourseAccessGrant
        fields = ["id", "user", "course", "reason", "expires_at", "revoked_at", "created_at", "granted_by", "is_active"]
        read_only_fields = ["id", "revoked_at", "created_at", "granted_by", "is_active"]

    def get_fields(self):
        fields = super().get_fields()
        fields["user"].queryset = User.objects.filter(is_active=True)
        return fields

    def validate_expires_at(self, value):
        from django.utils import timezone

        if value and value <= timezone.now():
            raise serializers.ValidationError("La date d'expiration doit être dans le futur.")
        return value

