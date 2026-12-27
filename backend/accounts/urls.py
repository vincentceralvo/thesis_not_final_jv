from django.urls import include, path
from rest_framework.routers import SimpleRouter

from . import views

router = SimpleRouter(trailing_slash=False)
router.register("admin/users", views.UserViewSet, "user")
router.register("admin/roles", views.RoleViewSet, "role")
router.register("admin/audit-logs", views.AuditLogViewSet, "audit-log")
router.register("admin/settings", views.SettingViewSet, "setting")

urlpatterns = [
    path("store", views.StoreView.as_view()),
    path("me", views.MeView.as_view()),
    path("me/avatar", views.AvatarView.as_view()),
    path("me/consents", views.ConsentView.as_view()),
    path("me/consents/<str:purpose>", views.ConsentDetailView.as_view()),
    path("admin/permissions", views.PermissionListView.as_view()),
    path("", include(router.urls)),
]
