from django.utils import timezone
from rest_framework import serializers

from common import storage
from products.models import Product
from products.serializers import ImageSerializer
from transactions.models import Transaction

from .models import CustomRequest, Order, OrderItem, OrderStatusHistory
from .services import next_statuses


class ItemInputSerializer(serializers.Serializer):
    variant_id = serializers.UUIDField()
    quantity = serializers.IntegerField(min_value=1, max_value=100)


class PlaceOrderSerializer(serializers.Serializer):
    items = ItemInputSerializer(many=True, allow_empty=False, max_length=50)
    customer_note = serializers.CharField(max_length=1000, allow_blank=True, required=False, default="")
    idempotency_key = serializers.UUIDField(required=False, help_text="Send the same key when retrying, so an order is never placed twice")


class StatusSerializer(serializers.Serializer):
    status = serializers.ChoiceField(Order.STATUSES)
    note = serializers.CharField(max_length=500, allow_blank=True, required=False, default="")


class CancelSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=500)


class OrderItemSerializer(serializers.ModelSerializer):
    image = serializers.SerializerMethodField()

    class Meta:
        model = OrderItem
        fields = ["id", "product_id", "variant_id", "product_name", "color_name", "color_hex", "size_name", "unit_price", "quantity",
                  "line_total", "image"]

    def get_image(self, item) -> dict | None:
        images = list(item.product.images.all()) if item.product else []
        return ImageSerializer(images[0]).data if images else None


class HistorySerializer(serializers.ModelSerializer):
    class Meta:
        model = OrderStatusHistory
        fields = ["id", "from_status", "to_status", "note", "created_at"]


class StaffHistorySerializer(HistorySerializer):
    changed_by = serializers.CharField(source="changed_by.display_name", default=None)

    class Meta(HistorySerializer.Meta):
        fields = [*HistorySerializer.Meta.fields, "changed_by"]


class OrderTransactionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Transaction
        fields = ["id", "transaction_number", "transaction_type", "amount", "payment_method", "paid_at"]


class OrderListSerializer(serializers.ModelSerializer):
    items = OrderItemSerializer(many=True)
    paid = serializers.SerializerMethodField()
    balance = serializers.SerializerMethodField()

    class Meta:
        model = Order
        fields = ["id", "order_number", "order_type", "status", "payment_status", "total", "paid", "balance", "items", "created_at"]

    def _paid(self, order):
        return sum((t.amount if t.transaction_type == Transaction.PAYMENT else -t.amount for t in order.transactions.all()), 0)

    def get_paid(self, order) -> str:
        return f"{self._paid(order):.2f}"

    def get_balance(self, order) -> str:
        return "0.00" if order.status == Order.CANCELLED else f"{order.total - self._paid(order):.2f}"


class OrderDetailSerializer(OrderListSerializer):
    history = HistorySerializer(many=True)
    transactions = OrderTransactionSerializer(many=True)
    production = serializers.SerializerMethodField()
    can_cancel = serializers.SerializerMethodField()

    class Meta(OrderListSerializer.Meta):
        fields = [*OrderListSerializer.Meta.fields, "customer_note", "cancellation_reason", "confirmed_at", "completed_at", "cancelled_at",
                  "history", "transactions", "production", "can_cancel"]

    def get_production(self, order) -> dict | None:
        job = getattr(order, "production_job", None)
        if not job:
            return None
        updates = [{"id": u.id, "status": u.status, "progress": u.progress, "note": u.note, "created_at": u.created_at}
                   for u in job.updates.all() if u.visible_to_customer]
        return {"status": job.status, "progress": job.progress, "due_date": job.due_date, "started_at": job.started_at,
                "completed_at": job.completed_at, "updates": updates}

    def get_can_cancel(self, order) -> bool:
        return order.status == Order.PENDING


class StaffOrderListSerializer(OrderListSerializer):
    customer = serializers.SerializerMethodField()

    class Meta(OrderListSerializer.Meta):
        fields = [*OrderListSerializer.Meta.fields, "customer"]

    def get_customer(self, order) -> dict:
        profile = order.customer.profile
        return {"id": order.customer_id, "name": profile.display_name, "email": profile.email, "phone": profile.phone}


class StaffOrderDetailSerializer(StaffOrderListSerializer, OrderDetailSerializer):
    history = StaffHistorySerializer(many=True)
    next_statuses = serializers.SerializerMethodField()
    production_job_id = serializers.UUIDField(source="production_job.id", default=None)
    custom_request_id = serializers.UUIDField(source="custom_request.id", default=None)

    class Meta(OrderDetailSerializer.Meta):
        fields = [*OrderDetailSerializer.Meta.fields, "customer", "next_statuses", "production_job_id", "custom_request_id"]

    def get_next_statuses(self, order) -> list[str]:
        return next_statuses(order)


class CustomRequestSerializer(serializers.ModelSerializer):
    title = serializers.CharField(min_length=3, max_length=160)
    description = serializers.CharField(min_length=10, max_length=4000)
    quantity = serializers.IntegerField(min_value=1, max_value=1000, default=1)
    budget = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=0, allow_null=True, required=False)
    measurements = serializers.DictField(child=serializers.DecimalField(max_digits=6, decimal_places=2, min_value=1, max_value=400),
                                         required=False, help_text="Name of the measurement to centimeters")
    product_id = serializers.PrimaryKeyRelatedField(source="product", queryset=Product.objects.published(), allow_null=True, required=False)
    product_name = serializers.CharField(source="product.name", read_only=True, default=None)
    order_number = serializers.CharField(source="order.order_number", read_only=True, default=None)
    quoted_total = serializers.SerializerMethodField()
    images = serializers.SerializerMethodField()

    class Meta:
        model = CustomRequest
        fields = ["id", "title", "description", "product_id", "product_name", "color_note", "size_note", "measurements", "quantity", "budget",
                  "needed_by", "status", "quoted_price", "quoted_total", "staff_response", "order_id", "order_number", "images", "created_at",
                  "updated_at"]
        read_only_fields = ["status", "quoted_price", "staff_response", "order_id"]

    def get_quoted_total(self, request) -> str | None:
        return None if request.quoted_price is None else f"{request.quoted_price * request.quantity:.2f}"

    def get_images(self, request) -> list[dict]:
        if not self.context.get("with_images"):
            return []
        return [{"id": i.id, "url": storage.signed_url(storage.CUSTOM_REFERENCES, i.storage_path)} for i in request.images.all()]

    def validate_needed_by(self, value):
        if value and value <= timezone.localdate():
            raise serializers.ValidationError("Choose a date after today.")
        return value

    def validate_measurements(self, value):
        if len(value) > 20 or any(len(name) > 40 for name in value):
            raise serializers.ValidationError("Use at most 20 measurements with short names.")
        return {name: float(number) for name, number in value.items()}


class StaffCustomRequestSerializer(CustomRequestSerializer):
    customer = serializers.SerializerMethodField()

    class Meta(CustomRequestSerializer.Meta):
        fields = [*CustomRequestSerializer.Meta.fields, "customer"]

    get_customer = StaffOrderListSerializer.get_customer


class ReviewSerializer(serializers.Serializer):
    action = serializers.ChoiceField([CustomRequest.UNDER_REVIEW, CustomRequest.QUOTED, CustomRequest.REJECTED])
    quoted_price = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=0, required=False, help_text="Per piece")
    staff_response = serializers.CharField(max_length=2000, allow_blank=True, required=False, default="")

    def validate(self, data):
        if data["action"] == CustomRequest.QUOTED and "quoted_price" not in data:
            raise serializers.ValidationError({"quoted_price": "Enter a price per piece."})
        if data["action"] == CustomRequest.REJECTED and not data["staff_response"].strip():
            raise serializers.ValidationError({"staff_response": "Tell the customer why."})
        return data
