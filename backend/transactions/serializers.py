from datetime import timedelta
from decimal import Decimal

from django.utils import timezone
from rest_framework import serializers

from orders.models import Order

from .models import Transaction, TransactionAdjustment


class PurchaseSerializer(serializers.ModelSerializer):
    order_number = serializers.CharField(source="order.order_number")

    class Meta:
        model = Transaction
        fields = ["id", "transaction_number", "order_id", "order_number", "transaction_type", "amount", "payment_method", "reference", "paid_at"]


class AdjustmentSerializer(serializers.ModelSerializer):
    adjusted_by = serializers.CharField(source="adjusted_by.display_name")

    class Meta:
        model = TransactionAdjustment
        fields = ["id", "previous_amount", "new_amount", "reason", "adjusted_by", "created_at"]


class TransactionSerializer(PurchaseSerializer):
    customer_name = serializers.CharField(source="order.customer.profile.display_name")
    recorded_by = serializers.CharField(source="recorded_by.display_name")
    adjustments = AdjustmentSerializer(many=True)

    class Meta(PurchaseSerializer.Meta):
        fields = [*PurchaseSerializer.Meta.fields, "original_amount", "customer_name", "recorded_by", "adjustments", "created_at"]


class RecordSerializer(serializers.Serializer):
    order_id = serializers.PrimaryKeyRelatedField(source="order", queryset=Order.objects.all())
    transaction_type = serializers.ChoiceField(Transaction.TYPES, default=Transaction.PAYMENT)
    amount = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal("0.01"))
    payment_method = serializers.ChoiceField(Transaction.METHODS)
    reference = serializers.CharField(max_length=120, allow_blank=True, required=False, default="")
    paid_at = serializers.DateTimeField(required=False)
    idempotency_key = serializers.UUIDField(required=False)

    def validate_paid_at(self, value):
        if value > timezone.now() + timedelta(minutes=5):
            raise serializers.ValidationError("The payment date can't be in the future.")
        return value


class AdjustSerializer(serializers.Serializer):
    new_amount = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=0, help_text="0 voids the transaction")
    reason = serializers.CharField(max_length=500)
