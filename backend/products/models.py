from django.db import models
from django.db.models import Exists, OuterRef, Q

from common import storage
from common.db import TimeStamped, UUIDModel


class Category(TimeStamped):
    name = models.CharField(max_length=80)
    slug = models.SlugField(max_length=100)
    description = models.TextField(default="", blank=True)
    sort_order = models.IntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta(TimeStamped.Meta):
        db_table = "product_categories"
        ordering = ["sort_order", "name"]


class Color(TimeStamped):
    name = models.CharField(max_length=60)
    hex = models.CharField(max_length=7)

    class Meta(TimeStamped.Meta):
        db_table = "product_colors"
        ordering = ["name"]


class Size(TimeStamped):
    name = models.CharField(max_length=30)
    sort_order = models.IntegerField(default=0)

    class Meta(TimeStamped.Meta):
        db_table = "product_sizes"
        ordering = ["sort_order", "name"]


class ProductQuerySet(models.QuerySet):
    def published(self):
        return self.filter(status=Product.ACTIVE, category__is_active=True)

    def available(self):
        """Published, and orderable now: made to order, or at least one variant in stock."""
        variants = Variant.objects.filter(product=OuterRef("pk"), is_active=True)
        return self.published().filter(
            Q(Exists(variants), product_type=Product.MADE_TO_ORDER)
            | Q(Exists(variants.filter(stock__quantity__gt=0)), product_type=Product.READY_MADE))


class Product(TimeStamped):
    READY_MADE, MADE_TO_ORDER = "ready_made", "made_to_order"
    DRAFT, ACTIVE, ARCHIVED = "draft", "active", "archived"

    category = models.ForeignKey(Category, models.RESTRICT, related_name="products")
    name = models.CharField(max_length=160)
    slug = models.SlugField(max_length=200)
    description = models.TextField(default="", blank=True)
    product_type = models.TextField(choices=[(READY_MADE, "Ready-made"), (MADE_TO_ORDER, "Made-to-order")])
    status = models.TextField(choices=[(s, s.title()) for s in (DRAFT, ACTIVE, ARCHIVED)], default=DRAFT)
    price = models.DecimalField(max_digits=12, decimal_places=2)
    cost_price = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    is_featured = models.BooleanField(default=False)
    tryon_type = models.TextField(choices=[(t, t.title()) for t in ("upper", "lower", "overall")], null=True, blank=True)
    production_days = models.IntegerField(null=True, blank=True)
    created_by = models.ForeignKey("accounts.Profile", models.SET_NULL, null=True, related_name="+", db_column="created_by")

    objects = ProductQuerySet.as_manager()

    class Meta(TimeStamped.Meta):
        db_table = "products"
        ordering = ["-created_at"]


class Variant(TimeStamped):
    product = models.ForeignKey(Product, models.CASCADE, related_name="variants")
    color = models.ForeignKey(Color, models.RESTRICT, related_name="variants")
    size = models.ForeignKey(Size, models.RESTRICT, related_name="variants")
    sku = models.TextField()
    is_active = models.BooleanField(default=True)

    class Meta(TimeStamped.Meta):
        db_table = "product_variants"
        ordering = ["color__name", "size__sort_order"]


class ProductImage(UUIDModel):
    product = models.ForeignKey(Product, models.CASCADE, related_name="images")
    color = models.ForeignKey(Color, models.SET_NULL, null=True, blank=True, related_name="+")
    storage_path = models.TextField()
    alt_text = models.CharField(max_length=200, default="", blank=True)
    is_primary = models.BooleanField(default=False)
    is_garment = models.BooleanField(default=False)
    width = models.IntegerField()
    height = models.IntegerField()
    sort_order = models.IntegerField(default=0)
    created_at = models.DateTimeField(db_default=models.functions.Now(), editable=False)

    class Meta(UUIDModel.Meta):
        db_table = "product_images"
        ordering = ["-is_primary", "sort_order", "created_at"]

    @property
    def url(self):
        return storage.public_url(self.storage_path)
