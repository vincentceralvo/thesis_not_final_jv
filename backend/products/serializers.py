from django.db import transaction
from django.utils.text import slugify
from rest_framework import serializers

from .models import Category, Color, Product, ProductImage, Size, Variant


def unique_slug(model, name, instance=None):
    base = slugify(name)[:80] or "item"
    slug, n = base, 2
    others = model.objects.exclude(pk=instance.pk) if instance else model.objects.all()
    while others.filter(slug=slug).exists():
        slug, n = f"{base}-{n}", n + 1
    return slug


class UniqueName(serializers.ModelSerializer):
    """Case-insensitive unique `name`, with a message next to the field."""

    def validate_name(self, value):
        value = " ".join(value.split())
        clash = self.Meta.model.objects.filter(name__iexact=value)
        if self.instance:
            clash = clash.exclude(pk=self.instance.pk)
        if clash.exists():
            raise serializers.ValidationError("This name is already used.")
        return value


class CategorySerializer(UniqueName):
    product_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = Category
        fields = ["id", "name", "slug", "description", "sort_order", "is_active", "product_count"]
        read_only_fields = ["slug"]

    def create(self, data):
        return super().create({**data, "slug": unique_slug(Category, data["name"])})


class ColorSerializer(UniqueName):
    hex = serializers.RegexField(r"^#[0-9A-Fa-f]{6}$", error_messages={"invalid": "Use a color code such as #A48374."})

    class Meta:
        model = Color
        fields = ["id", "name", "hex"]

    def validate_hex(self, value):
        return value.upper()


class SizeSerializer(UniqueName):
    class Meta:
        model = Size
        fields = ["id", "name", "sort_order"]


class ImageSerializer(serializers.ModelSerializer):
    url = serializers.CharField(read_only=True)
    color_id = serializers.PrimaryKeyRelatedField(source="color", queryset=Color.objects.all(), allow_null=True, required=False)

    class Meta:
        model = ProductImage
        fields = ["id", "url", "color_id", "alt_text", "is_primary", "is_garment", "width", "height", "sort_order"]
        read_only_fields = ["width", "height"]


class CatalogVariantSerializer(serializers.ModelSerializer):
    color = ColorSerializer()
    size = SizeSerializer()
    in_stock = serializers.SerializerMethodField()
    max_quantity = serializers.SerializerMethodField()

    class Meta:
        model = Variant
        fields = ["id", "sku", "color", "size", "in_stock", "max_quantity"]

    def get_max_quantity(self, variant) -> int:
        if variant.product.product_type == Product.MADE_TO_ORDER:
            return 100
        return min(getattr(getattr(variant, "stock", None), "quantity", 0), 100)

    def get_in_stock(self, variant) -> bool:
        return self.get_max_quantity(variant) > 0


class CatalogSerializer(serializers.ModelSerializer):
    """What customers see. Cost price and exact large stock counts stay internal."""

    category = serializers.SerializerMethodField()
    image = serializers.SerializerMethodField()
    colors = serializers.SerializerMethodField()
    in_stock = serializers.SerializerMethodField()

    class Meta:
        model = Product
        fields = ["id", "name", "slug", "category", "product_type", "status", "price", "is_featured", "tryon_type",
                  "image", "colors", "in_stock"]

    def _variants(self, product):
        rows = [v for v in product.variants.all() if v.is_active]
        for row in rows:
            row.product = product
        return rows

    def get_category(self, product) -> dict:
        return {"name": product.category.name, "slug": product.category.slug}

    def get_image(self, product) -> dict | None:
        """The main photo, or one in a color the customer filtered by."""
        images, wanted = list(product.images.all()), self.context.get("colors")
        if wanted:
            images.sort(key=lambda i: i.color_id not in wanted)
        return ImageSerializer(images[0]).data if images else None

    def get_colors(self, product) -> list[dict]:
        return ColorSerializer(list({v.color_id: v.color for v in self._variants(product)}.values()), many=True).data

    def get_in_stock(self, product) -> bool:
        one = CatalogVariantSerializer()
        return any(one.get_in_stock(v) for v in self._variants(product))


class CatalogDetailSerializer(CatalogSerializer):
    images = ImageSerializer(many=True)
    variants = serializers.SerializerMethodField()

    class Meta(CatalogSerializer.Meta):
        fields = [*CatalogSerializer.Meta.fields, "description", "production_days", "images", "variants"]

    def get_variants(self, product) -> list[dict]:
        return CatalogVariantSerializer(self._variants(product), many=True).data


class AdminVariantSerializer(serializers.ModelSerializer):
    color = ColorSerializer(read_only=True)
    size = SizeSerializer(read_only=True)
    quantity = serializers.IntegerField(source="stock.quantity", read_only=True, default=0)

    class Meta:
        model = Variant
        fields = ["id", "sku", "color", "size", "is_active", "quantity"]
        read_only_fields = ["sku"]


class ProductSerializer(serializers.ModelSerializer):
    category_id = serializers.PrimaryKeyRelatedField(source="category", queryset=Category.objects.all())
    category_name = serializers.CharField(source="category.name", read_only=True)
    price = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=0)
    cost_price = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=0, allow_null=True, required=False)
    production_days = serializers.IntegerField(min_value=1, max_value=365, allow_null=True, required=False)
    images = ImageSerializer(many=True, read_only=True)
    variants = AdminVariantSerializer(many=True, read_only=True)

    class Meta:
        model = Product
        fields = ["id", "name", "slug", "description", "category_id", "category_name", "product_type", "status", "price", "cost_price",
                  "is_featured", "tryon_type", "production_days", "images", "variants", "created_at", "updated_at"]
        read_only_fields = ["slug"]

    def validate(self, data):
        def value(name):
            return data.get(name, getattr(self.instance, name, None))

        if value("product_type") == Product.MADE_TO_ORDER and not value("production_days"):
            raise serializers.ValidationError({"production_days": "Enter how many days this usually takes to make."})
        if self.instance and "product_type" in data and data["product_type"] != self.instance.product_type \
                and self.instance.order_items.exists():
            raise serializers.ValidationError({"product_type": "This product already has orders, so its type can't change."})
        if value("status") == Product.ACTIVE and (not self.instance or self.instance.status != Product.ACTIVE):
            missing = [] if self.instance and self.instance.variants.filter(is_active=True).exists() else ["a size and color"]
            missing += [] if self.instance and self.instance.images.exists() else ["an image"]
            if missing:
                raise serializers.ValidationError({"status": f"Add {' and '.join(missing)} before publishing."})
        return data

    @transaction.atomic
    def create(self, data):
        return super().create({**data, "slug": unique_slug(Product, data["name"])})


class VariantCreateSerializer(serializers.Serializer):
    color_ids = serializers.PrimaryKeyRelatedField(many=True, queryset=Color.objects.all(), allow_empty=False)
    size_ids = serializers.PrimaryKeyRelatedField(many=True, queryset=Size.objects.all(), allow_empty=False)
