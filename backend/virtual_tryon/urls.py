from django.urls import path
from rest_framework.routers import SimpleRouter

from .views import TryOnStatusView, TryOnViewSet

router = SimpleRouter(trailing_slash=False)
router.register("tryon", TryOnViewSet, "tryon")
urlpatterns = [
    path("tryon/status", TryOnStatusView.as_view()),
    path("tryon", TryOnViewSet.as_view({"get": "list", "post": "create", "delete": "clear"}, throttle_scope="ai")),
    *router.urls,
]
