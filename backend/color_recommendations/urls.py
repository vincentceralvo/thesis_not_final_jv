from django.urls import path
from rest_framework.routers import SimpleRouter

from .views import AnalysisViewSet, PaletteViewSet

router = SimpleRouter(trailing_slash=False)
router.register("skin-tone", AnalysisViewSet, "skin-tone")
router.register("palettes", PaletteViewSet, "palette")
urlpatterns = [
    path("skin-tone", AnalysisViewSet.as_view({"get": "list", "post": "create"}, throttle_scope="ai")),
    *router.urls,
]
