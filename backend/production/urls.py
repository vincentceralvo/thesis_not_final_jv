from django.urls import include, path
from rest_framework.routers import SimpleRouter

from . import views

router = SimpleRouter(trailing_slash=False)
router.register("admin/production/jobs", views.JobViewSet, "job")
urlpatterns = [path("admin/production/staff", views.ProductionStaffView.as_view()), path("", include(router.urls))]
