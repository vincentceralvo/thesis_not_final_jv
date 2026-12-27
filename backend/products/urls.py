from django.urls import include, path
from rest_framework.routers import SimpleRouter

from . import views

router = SimpleRouter(trailing_slash=False)
router.register("catalog/products", views.CatalogViewSet, "catalog")
router.register("admin/categories", views.CategoryViewSet, "category")
router.register("admin/colors", views.ColorViewSet, "color")
router.register("admin/sizes", views.SizeViewSet, "size")
router.register("admin/products", views.ProductViewSet, "product")
router.register("admin/variants", views.VariantViewSet, "variant")
router.register("admin/product-images", views.ProductImageViewSet, "product-image")

urlpatterns = [path("catalog/filters", views.CatalogFiltersView.as_view()), path("", include(router.urls))]
