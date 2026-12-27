from rest_framework.routers import SimpleRouter

from . import views

router = SimpleRouter(trailing_slash=False)
router.register("admin/inventory", views.StockViewSet, "stock")
router.register("admin/inventory-movements", views.MovementViewSet, "movement")
urlpatterns = router.urls
