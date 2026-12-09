from django.urls import include, path
from rest_framework.routers import SimpleRouter

from . import admin_views, views

router = SimpleRouter()
router.register("groups", views.GroupViewSet, basename="community-group")
router.register("posts", views.PostViewSet, basename="community-post")
router.register("comments", views.CommentViewSet, basename="community-comment")

admin_router = SimpleRouter()
admin_router.register("groups", admin_views.AdminGroupViewSet, basename="admin-community-group")
admin_router.register("posts", admin_views.AdminPostViewSet, basename="admin-community-post")
admin_router.register("comments", admin_views.AdminCommentViewSet, basename="admin-community-comment")
admin_router.register("reports", admin_views.AdminReportViewSet, basename="admin-community-report")

urlpatterns = [
    path("community/me/profile/", views.MyCommunityProfileView.as_view(), name="community-my-profile"),
    path("community/members/<int:pk>/", views.MemberView.as_view(), name="community-member"),
    path("community/", include(router.urls)),
    path("admin/community/", include(admin_router.urls)),
]
