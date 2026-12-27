from django.db import models

from common.db import ColumnDefault, TimeStamped, UUIDModel


class Order(TimeStamped):
    PENDING, CONFIRMED, IN_PRODUCTION, QUALITY_CHECKING, READY, COMPLETED, CANCELLED = STATUSES = (
        "pending", "confirmed", "in_production", "quality_checking", "ready_for_pickup", "completed", "cancelled")
    READY_MADE, MADE_TO_ORDER, CUSTOM = TYPES = ("ready_made", "made_to_order", "custom")

    order_number = models.TextField(db_default=ColumnDefault(), editable=False)
    customer = models.ForeignKey("customers.Customer", models.RESTRICT, related_name="orders")
    order_type = models.TextField()
    status = models.TextField(default=PENDING)
    payment_status = models.TextField(default="unpaid")
    total = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    customer_note = models.CharField(max_length=1000, default="", blank=True)
    cancellation_reason = models.TextField(null=True)
    idempotency_key = models.UUIDField(null=True)
    confirmed_at = models.DateTimeField(null=True)
    completed_at = models.DateTimeField(null=True)
    cancelled_at = models.DateTimeField(null=True)

    class Meta(TimeStamped.Meta):
        db_table = "orders"
        ordering = ["-created_at"]


class OrderItem(UUIDModel):
    """Names and prices are copied at order time, so later catalog edits never change an order."""

    order = models.ForeignKey(Order, models.CASCADE, related_name="items")
    product = models.ForeignKey("products.Product", models.RESTRICT, null=True, related_name="order_items")
    variant = models.ForeignKey("products.Variant", models.RESTRICT, null=True, related_name="order_items")
    product_name = models.TextField()
    color_name = models.TextField(default="")
    color_hex = models.TextField(null=True)
    size_name = models.TextField(default="")
    unit_price = models.DecimalField(max_digits=12, decimal_places=2)
    unit_cost = models.DecimalField(max_digits=12, decimal_places=2, null=True)
    quantity = models.IntegerField()
    line_total = models.GeneratedField(expression=models.F("unit_price") * models.F("quantity"), db_persist=True,
                                       output_field=models.DecimalField(max_digits=12, decimal_places=2))
    created_at = models.DateTimeField(db_default=models.functions.Now(), editable=False)

    class Meta(UUIDModel.Meta):
        db_table = "order_items"
        ordering = ["created_at", "product_name"]


class OrderStatusHistory(UUIDModel):
    order = models.ForeignKey(Order, models.CASCADE, related_name="history")
    from_status = models.TextField(null=True)
    to_status = models.TextField()
    note = models.TextField(default="")
    changed_by = models.ForeignKey("accounts.Profile", models.SET_NULL, null=True, related_name="+", db_column="changed_by")
    created_at = models.DateTimeField(db_default=models.functions.Now(), editable=False)

    class Meta(UUIDModel.Meta):
        db_table = "order_status_history"
        ordering = ["created_at"]


class CustomRequest(TimeStamped):
    SUBMITTED, UNDER_REVIEW, QUOTED, ACCEPTED, REJECTED, CANCELLED = STATUSES = (
        "submitted", "under_review", "quoted", "accepted", "rejected", "cancelled")

    customer = models.ForeignKey("customers.Customer", models.RESTRICT, related_name="custom_requests")
    product = models.ForeignKey("products.Product", models.SET_NULL, null=True, blank=True, related_name="+")
    order = models.OneToOneField(Order, models.RESTRICT, null=True, related_name="custom_request")
    title = models.CharField(max_length=160)
    description = models.CharField(max_length=4000)
    color_note = models.CharField(max_length=200, default="", blank=True)
    size_note = models.CharField(max_length=200, default="", blank=True)
    measurements = models.JSONField(default=dict, blank=True)
    quantity = models.IntegerField(default=1)
    budget = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    needed_by = models.DateField(null=True, blank=True)
    status = models.TextField(default=SUBMITTED)
    quoted_price = models.DecimalField(max_digits=12, decimal_places=2, null=True)
    staff_response = models.TextField(default="")
    reviewed_by = models.ForeignKey("accounts.Profile", models.SET_NULL, null=True, related_name="+", db_column="reviewed_by")

    class Meta(TimeStamped.Meta):
        db_table = "custom_requests"
        ordering = ["-created_at"]


class CustomRequestImage(UUIDModel):
    request = models.ForeignKey(CustomRequest, models.CASCADE, related_name="images")
    storage_path = models.TextField()
    created_at = models.DateTimeField(db_default=models.functions.Now(), editable=False)

    class Meta(UUIDModel.Meta):
        db_table = "custom_request_images"
        ordering = ["created_at"]
