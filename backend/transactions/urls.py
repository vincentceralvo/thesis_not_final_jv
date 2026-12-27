from rest_framework.routers import SimpleRouter

from . import views

router = SimpleRouter(trailing_slash=False)
router.register("purchases", views.PurchaseViewSet, "purchase")
router.register("admin/transactions", views.TransactionViewSet, "transaction")
urlpatterns = router.urls
