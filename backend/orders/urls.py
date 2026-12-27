from rest_framework.routers import SimpleRouter

from . import views

router = SimpleRouter(trailing_slash=False)
router.register("orders", views.OrderViewSet, "order")
router.register("custom-requests", views.CustomRequestViewSet, "custom-request")
router.register("admin/orders", views.StaffOrderViewSet, "staff-order")
router.register("admin/custom-requests", views.StaffCustomRequestViewSet, "staff-custom-request")
urlpatterns = router.urls
