from rest_framework import serializers

from products.models import Variant
from products.serializers import ColorSerializer

from .models import Stock, StockMovement


class StockSerializer(serializers.ModelSerializer):
    variant_id = serializers.UUIDField(read_only=True)
    sku = serializers.CharField(source="variant.sku", read_only=True)
    product_id = serializers.UUIDField(source="variant.product_id", read_only=True)
    product_name = serializers.CharField(source="variant.product.name", read_only=True)
    product_status = serializers.CharField(source="variant.product.status", read_only=True)
    color = ColorSerializer(source="variant.color", read_only=True)
    size = serializers.CharField(source="variant.size.name", read_only=True)
    is_low = serializers.SerializerMethodField()
    low_stock_threshold = serializers.IntegerField(min_value=0, max_value=10000)

    class Meta:
        model = Stock
        fields = ["id", "variant_id", "sku", "product_id", "product_name", "product_status", "color", "size", "quantity",
                  "low_stock_threshold", "is_low", "updated_at"]
        read_only_fields = ["quantity", "updated_at"]

    def get_is_low(self, stock) -> bool:
        return stock.quantity <= stock.low_stock_threshold


class MovementSerializer(serializers.ModelSerializer):
    sku = serializers.CharField(source="variant.sku", read_only=True)
    product_name = serializers.CharField(source="variant.product.name", read_only=True)
    variant_label = serializers.SerializerMethodField()
    staff_name = serializers.CharField(source="staff.display_name", read_only=True)
    order_number = serializers.CharField(source="order.order_number", read_only=True, default=None)

    class Meta:
        model = StockMovement
        fields = ["id", "sku", "product_name", "variant_label", "movement_type", "quantity_change", "quantity_after", "reason",
                  "order_id", "order_number", "staff_name", "created_at"]

    def get_variant_label(self, movement) -> str:
        return f"{movement.variant.color.name}, {movement.variant.size.name}"


class MovementCreateSerializer(serializers.Serializer):
    variant_id = serializers.PrimaryKeyRelatedField(source="variant", queryset=Variant.objects.filter(product__product_type="ready_made"))
    movement_type = serializers.ChoiceField([StockMovement.STOCK_IN, StockMovement.STOCK_OUT, StockMovement.ADJUSTMENT])
    quantity = serializers.IntegerField(min_value=-100000, max_value=100000,
                                        help_text="How many to add or remove. For an adjustment, the counted stock.")
    reason = serializers.CharField(max_length=300)

    def validate(self, data):
        if data["quantity"] < (0 if data["movement_type"] == StockMovement.ADJUSTMENT else 1):
            raise serializers.ValidationError({"quantity": "Enter a positive number."})
        return data
