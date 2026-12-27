from django.db import models

from common.db import ColumnDefault, TimeStamped, UUIDModel


class Stock(TimeStamped):
    variant = models.OneToOneField("products.Variant", models.CASCADE, related_name="stock")
    quantity = models.IntegerField(default=0, editable=False)  # changed only by the database, from StockMovement rows
    low_stock_threshold = models.IntegerField(default=5)

    class Meta(TimeStamped.Meta):
        db_table = "inventory"


class StockMovement(UUIDModel):
    STOCK_IN, STOCK_OUT, ADJUSTMENT = "stock_in", "stock_out", "adjustment"
    ORDER_CONFIRMED, ORDER_CANCELLED = "order_confirmed", "order_cancelled"

    variant = models.ForeignKey("products.Variant", models.RESTRICT, related_name="movements")
    movement_type = models.TextField()
    quantity_change = models.IntegerField()
    quantity_after = models.IntegerField(default=0)  # filled in by the database
    reason = models.TextField()
    order = models.ForeignKey("orders.Order", models.RESTRICT, null=True, related_name="stock_movements")
    staff = models.ForeignKey("accounts.Profile", models.RESTRICT, related_name="+")
    created_at = models.DateTimeField(db_default=ColumnDefault(), editable=False)

    class Meta(UUIDModel.Meta):
        db_table = "inventory_movements"
        ordering = ["-created_at"]
