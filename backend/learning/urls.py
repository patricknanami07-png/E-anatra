from django.urls import include, path
from rest_framework.routers import SimpleRouter

from . import studio, views
from .files import answer_file

studio_router = SimpleRouter()
studio_router.register("assessments", studio.StudioAssessmentViewSet, basename="studio-assessment")
studio_router.register("questions", studio.StudioQuestionViewSet, basename="studio-question")
studio_router.register("attempts", studio.StudioAttemptViewSet, basename="studio-attempt")

admin_router = SimpleRouter()
admin_router.register("badges", studio.AdminBadgeViewSet, basename="admin-badge")
admin_router.register("challenges", studio.AdminChallengeViewSet, basename="admin-challenge")

urlpatterns = [
    path("learn/lessons/<int:pk>/complete/", views.LessonCompleteView.as_view(), name="lesson-complete"),
    path("learn/courses/<slug:slug>/progress/", views.CourseProgressView.as_view(), name="course-progress"),
    path("learn/courses/<slug:slug>/assessments/", views.CourseAssessmentsView.as_view(), name="course-assessments"),
    path("learn/assessments/<int:pk>/", views.AssessmentInfoView.as_view(), name="assessment-info"),
    path("learn/assessments/<int:pk>/start/", views.StartAttemptView.as_view(), name="assessment-start"),
    path("learn/attempts/<int:pk>/", views.AttemptDetailView.as_view(), name="attempt-detail"),
    path("learn/attempts/<int:pk>/answers/", views.SaveAnswersView.as_view(), name="attempt-answers"),
    path("learn/attempts/<int:pk>/files/", views.UploadAnswerFileView.as_view(), name="attempt-files"),
    path("learn/attempts/<int:pk>/submit/", views.SubmitAttemptView.as_view(), name="attempt-submit"),
    path("learn/leaderboard/", views.LeaderboardView.as_view(), name="leaderboard"),
    path("learn/challenges/", views.ChallengesView.as_view(), name="challenges"),
    path("answers/<int:pk>/link/", views.AnswerLinkView.as_view(), name="answer-link"),
    path("answer-files/<str:token>/", answer_file, name="answer-file"),
    path("me/dashboard/", views.DashboardView.as_view(), name="me-dashboard"),
    path("me/attempts/", views.MyAttemptsView.as_view(), name="me-attempts"),
    path("me/gamification/", views.GamificationView.as_view(), name="me-gamification"),
    path("me/notifications/", views.NotificationListView.as_view(), name="me-notifications"),
    path("me/notifications/read-all/", views.NotificationReadAllView.as_view(), name="me-notifications-read-all"),
    path("me/notifications/<int:pk>/read/", views.NotificationReadView.as_view(), name="me-notification-read"),
    path("me/notification-settings/", views.NotificationSettingsView.as_view(), name="me-notification-settings"),
    path("studio/courses/<int:pk>/students/", studio.CourseStudentsView.as_view(), name="studio-course-students"),
    path("studio/courses/<int:pk>/stats/", studio.CourseStatsView.as_view(), name="studio-course-stats"),
    path("studio/", include(studio_router.urls)),
    path("admin/", include(admin_router.urls)),
]
