import uuid

from django.db import transaction
from django.db.models import Count, Max, Min, Prefetch, Q
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from common import storage
from common.api import DomainError
from common.audit import audit
from common.images import clean_image
from common.params import get_choice, get_decimal, get_uuids

from .models import Category, Color, Product, ProductImage, Size, Variant
from .serializers import (
    AdminVariantSerializer,
    CatalogDetailSerializer,
    CatalogSerializer,
    CategorySerializer,
    ColorSerializer,
    ImageSerializer,
    ProductSerializer,
    SizeSerializer,
    VariantCreateSerializer,
)

IMAGE_UPLOAD = {"multipart/form-data": {"type": "object", "properties": {"image": {"type": "string", "format": "binary"}}}}
SORTS = {"newest": ["-created_at"], "price_low": ["price", "name"], "price_high": ["-price", "name"], "name": ["name"]}


def with_details(rows):
    return rows.select_related("category").prefetch_related(
        "images", Prefetch("variants", Variant.objects.select_related("color", "size", "stock")))


class CatalogViewSet(viewsets.ReadOnlyModelViewSet):
    """The public catalog: published products only."""

    access = "public"
    lookup_field = "slug"
    queryset = Product.objects.none()

    def get_serializer_class(self):
        return CatalogDetailSerializer if self.action == "retrieve" else CatalogSerializer

    def get_queryset(self):
        if self.action == "retrieve":
            return with_details(Product.objects.published())
        params = self.request.query_params
        rows = Product.objects.available()
        for word in params.get("search", "").split()[:8]:
            rows = rows.filter(Q(name__icontains=word) | Q(description__icontains=word) | Q(category__name__icontains=word))
        if category := params.get("category"):
            rows = rows.filter(category__slug=category)
        if kind := get_choice(params, "type", [Product.READY_MADE, Product.MADE_TO_ORDER]):
            rows = rows.filter(product_type=kind)
        # Color and size must match the same variant, and that variant must be orderable.
        colors, sizes = get_uuids(params, "colors"), get_uuids(params, "sizes")
        if colors or sizes:
            variants = Variant.objects.filter(is_active=True).filter(
                Q(product__product_type=Product.MADE_TO_ORDER) | Q(stock__quantity__gt=0))
            if colors:
                variants = variants.filter(color__in=colors)
            if sizes:
                variants = variants.filter(size__in=sizes)
            rows = rows.filter(pk__in=variants.values("product_id"))
        if (low := get_decimal(params, "min_price")) is not None:
            rows = rows.filter(price__gte=low)
        if (high := get_decimal(params, "max_price")) is not None:
            rows = rows.filter(price__lte=high)
        if params.get("featured") == "true":
            rows = rows.filter(is_featured=True)
        if params.get("tryon") == "true":
            rows = rows.filter(tryon_type__isnull=False, images__is_garment=True).distinct()
        sort = get_choice(params, "sort", list(SORTS)) or "newest"
        return with_details(rows.order_by(*SORTS[sort]))

    def get_serializer_context(self):
        return {**super().get_serializer_context(), "colors": set(get_uuids(self.request.query_params, "colors"))}

    @extend_schema(parameters=[OpenApiParameter(n) for n in (
        "search", "category", "type", "colors", "sizes", "min_price", "max_price", "featured", "tryon", "sort")])
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)


class CatalogFiltersView(APIView):
    access = "public"

    @extend_schema(responses={200: dict}, summary="Categories, colors, sizes and price range that have available products")
    def get(self, request):
        products = Product.objects.available()
        variants = Variant.objects.filter(product__in=products, is_active=True)
        categories = Category.objects.filter(products__in=products).annotate(product_count=Count("products", distinct=True))
        return Response({
            "categories": CategorySerializer(categories, many=True).data,
            "colors": ColorSerializer(Color.objects.filter(variants__in=variants).distinct(), many=True).data,
            "sizes": SizeSerializer(Size.objects.filter(variants__in=variants).distinct(), many=True).data,
            "price": products.order_by().aggregate(min=Min("price"), max=Max("price")),
        })


class AdminViewSet(viewsets.ModelViewSet):
    """Shared by categories, colors and sizes: list, add, edit, delete, with an audit entry for each change."""

    access = {"list": "products.view", "retrieve": "products.view", "*": "products.manage"}
    http_method_names = ["get", "post", "patch", "delete"]
    pagination_class = None

    @transaction.atomic
    def perform_create(self, serializer):
        audit(self.request, "catalog.create", serializer.save(), {"name": serializer.instance.name})

    @transaction.atomic
    def perform_update(self, serializer):
        audit(self.request, "catalog.update", serializer.save(), {k: str(v) for k, v in serializer.validated_data.items()})

    @transaction.atomic
    def perform_destroy(self, instance):
        audit(self.request, "catalog.delete", instance, {"name": instance.name})
        instance.delete()


class CategoryViewSet(AdminViewSet):
    serializer_class = CategorySerializer
    queryset = Category.objects.annotate(product_count=Count("products"))

    def perform_destroy(self, instance):
        if instance.products.exists():
            raise DomainError("This category has products. Move them first, or hide the category.", "in_use")
        super().perform_destroy(instance)


class UsedByVariants(AdminViewSet):
    def perform_destroy(self, instance):
        if instance.variants.exists():
            raise DomainError(f"{instance.name} is used by products, so it can't be deleted.", "in_use")
        super().perform_destroy(instance)


class ColorViewSet(UsedByVariants):
    serializer_class = ColorSerializer
    queryset = Color.objects.all()


class SizeViewSet(UsedByVariants):
    serializer_class = SizeSerializer
    queryset = Size.objects.all()


class ProductViewSet(viewsets.ModelViewSet):
    """Product management. Products are archived, not deleted, so past orders keep their records."""

    access = {"list": "products.view", "retrieve": "products.view", "*": "products.manage"}
    http_method_names = ["get", "post", "patch", "delete"]
    throttle_scope = None
    serializer_class = ProductSerializer
    queryset = Product.objects.none()

    def get_queryset(self):
        params = self.request.query_params
        rows = Product.objects.all()
        if self.action == "list":
            if search := params.get("search", "").strip():
                rows = rows.filter(Q(name__icontains=search) | Q(variants__sku__icontains=search)).distinct()
            if value := get_choice(params, "status", [Product.DRAFT, Product.ACTIVE, Product.ARCHIVED]):
                rows = rows.filter(status=value)
            if value := get_choice(params, "type", [Product.READY_MADE, Product.MADE_TO_ORDER]):
                rows = rows.filter(product_type=value)
            if value := get_uuids(params, "category"):
                rows = rows.filter(category__in=value)
        return with_details(rows)

    def _fresh(self, pk, code=200):
        return Response(ProductSerializer(with_details(Product.objects.all()).get(pk=pk)).data, status=code)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            product = serializer.save(created_by_id=request.user.id)
            audit(request, "product.create", product, {"name": product.name})
        return self._fresh(product.pk, status.HTTP_201_CREATED)

    def partial_update(self, request, *args, **kwargs):
        product = self.get_object()
        serializer = self.get_serializer(product, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        changes = {k: {"from": str(getattr(product, k)), "to": str(v)} for k, v in serializer.validated_data.items()
                   if k != "category" and getattr(product, k) != v}
        with transaction.atomic():
            serializer.save()
            audit(request, "product.update", product, {"name": product.name, "changes": changes})
        return self._fresh(product.pk)

    def destroy(self, request, *args, **kwargs):
        """Only an unused draft can be deleted."""
        product = self.get_object()
        if product.status != Product.DRAFT or product.order_items.exists() or product.variants.filter(movements__isnull=False).exists():
            raise DomainError("Only an unused draft can be deleted. Archive this product instead.", "in_use")
        paths = [image.storage_path for image in product.images.all()]
        with transaction.atomic():
            audit(request, "product.delete", product, {"name": product.name})
            product.delete()
        storage.delete(storage.PRODUCT_IMAGES, paths)
        return Response(status=status.HTTP_204_NO_CONTENT)

    @extend_schema(request=VariantCreateSerializer, responses=ProductSerializer, summary="Add every missing color and size combination")
    @action(detail=True, methods=["post"])
    def variants(self, request, pk=None):
        product = self.get_object()
        serializer = VariantCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            Product.objects.select_for_update().get(pk=product.pk)
            have = set(product.variants.values_list("color_id", "size_id"))
            for color in serializer.validated_data["color_ids"]:
                for size in serializer.validated_data["size_ids"]:
                    if (color.id, size.id) in have:
                        continue
                    Variant.objects.create(product=product, color=color, size=size, sku=f"SKU-{uuid.uuid4().hex[:10].upper()}")
                    have.add((color.id, size.id))
            audit(request, "product.variants", product, {"name": product.name, "variants": len(have)})
        return self._fresh(product.pk, status.HTTP_201_CREATED)

    @extend_schema(request=IMAGE_UPLOAD, responses=ProductSerializer)
    @action(detail=True, methods=["post"], throttle_scope="upload")
    def images(self, request, pk=None):
        product = self.get_object()
        if product.images.count() >= 12:
            raise DomainError("A product can have at most 12 images.", "too_many_images")
        image = clean_image(request.FILES.get("image"), min_side=400)
        path = storage.upload(storage.PRODUCT_IMAGES, f"{product.id}/{uuid.uuid4()}.jpg", image.content)
        with transaction.atomic():
            Product.objects.select_for_update().get(pk=product.pk)
            count = product.images.count()
            ProductImage.objects.create(product=product, storage_path=path, alt_text=product.name, width=image.width, height=image.height,
                                        is_primary=count == 0, sort_order=count)
            audit(request, "product.image_add", product, {"name": product.name})
        return self._fresh(product.pk, status.HTTP_201_CREATED)


class VariantViewSet(viewsets.GenericViewSet):
    access = "products.manage"
    queryset = Variant.objects.select_related("color", "size", "stock")
    serializer_class = AdminVariantSerializer

    @extend_schema(request=AdminVariantSerializer, responses=AdminVariantSerializer, summary="Offer or stop offering a variant")
    def partial_update(self, request, pk=None):
        variant = self.get_object()
        serializer = self.get_serializer(variant, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            serializer.save()
            audit(request, "variant.update", variant, {"sku": variant.sku, "is_active": variant.is_active})
        return Response(serializer.data)


class ProductImageViewSet(viewsets.GenericViewSet):
    access = "products.manage"
    queryset = ProductImage.objects.all()
    serializer_class = ImageSerializer

    @extend_schema(request=ImageSerializer, responses=ImageSerializer)
    def partial_update(self, request, pk=None):
        image = self.get_object()
        serializer = self.get_serializer(image, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        if serializer.validated_data.get("is_primary") is False:
            raise DomainError("Choose another image as the main one instead.", "primary_required")
        with transaction.atomic():
            if serializer.validated_data.get("is_primary"):
                ProductImage.objects.filter(product=image.product_id, is_primary=True).exclude(pk=image.pk).update(is_primary=False)
            serializer.save()
            audit(request, "product.image_update", image, {k: str(v) for k, v in serializer.validated_data.items()})
        return Response(serializer.data)

    def destroy(self, request, pk=None):
        image = self.get_object()
        with transaction.atomic():
            product = Product.objects.select_for_update().get(pk=image.product_id)
            if product.status == Product.ACTIVE and product.images.count() == 1:
                raise DomainError("A published product needs at least one image.", "image_required")
            audit(request, "product.image_delete", image, {"product": product.name})
            image.delete()
            if image.is_primary and (following := product.images.first()):
                following.is_primary = True
                following.save(update_fields=["is_primary"])
        storage.delete(storage.PRODUCT_IMAGES, [image.storage_path])
        return Response(status=status.HTTP_204_NO_CONTENT)
