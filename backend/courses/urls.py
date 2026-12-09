from django.urls import include, path
from rest_framework.routers import SimpleRouter

from . import studio, views

catalog = SimpleRouter()
catalog.register("schools", views.SchoolViewSet, basename="catalog-school")
catalog.register("categories", views.CategoryViewSet, basename="catalog-category")
catalog.register("courses", views.CatalogCourseViewSet, basename="catalog-course")

studio_router = SimpleRouter()
studio_router.register("courses", studio.StudioCourseViewSet, basename="studio-course")
studio_router.register("modules", studio.StudioModuleViewSet, basename="studio-module")
studio_router.register("chapters", studio.StudioChapterViewSet, basename="studio-chapter")
studio_router.register("lessons", studio.StudioLessonViewSet, basename="studio-lesson")
studio_router.register("resources", studio.StudioResourceViewSet, basename="studio-resource")

admin_router = SimpleRouter()
admin_router.register("schools", studio.AdminSchoolViewSet, basename="admin-school")
admin_router.register("categories", studio.AdminCategoryViewSet, basename="admin-category")
admin_router.register("access-grants", studio.AdminAccessGrantViewSet, basename="admin-access-grant")

urlpatterns = [
    path("catalog/instructors/", views.InstructorListView.as_view(), name="catalog-instructors"),
    path("catalog/", include(catalog.urls)),
    path("me/enrollments/", views.MyEnrollmentsView.as_view(), name="me-enrollments"),
    path("me/favorites/", views.MyFavoritesView.as_view(), name="me-favorites"),
    path("learn/lessons/<int:pk>/", views.LessonDetailView.as_view(), name="learn-lesson"),
    path("learn/resources/<int:pk>/link/", views.ResourceLinkView.as_view(), name="learn-resource-link"),
    path("files/<str:token>/", views.resource_file, name="resource-file"),
    path("studio/", include(studio_router.urls)),
    path("admin/", include(admin_router.urls)),
]
