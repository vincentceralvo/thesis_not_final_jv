from rest_framework.routers import SimpleRouter

from .views import CustomerViewSet

router = SimpleRouter(trailing_slash=False)
router.register("admin/customers", CustomerViewSet, "customer")
urlpatterns = router.urls
