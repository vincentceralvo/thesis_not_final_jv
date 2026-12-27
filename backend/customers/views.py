from django.db.models import Count, DecimalField, Max, OuterRef, Q, Subquery, Sum, Value
from django.db.models.functions import Coalesce
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import mixins, serializers, viewsets

from transactions.models import Transaction

from .models import Customer


def _paid(kind):
    total = Transaction.objects.filter(order__customer=OuterRef("pk"), transaction_type=kind).order_by().values("order__customer").annotate(
        t=Sum("amount")).values("t")
    return Coalesce(Subquery(total), Value(0), output_field=DecimalField(max_digits=14, decimal_places=2))


class CustomerSerializer(serializers.ModelSerializer):
    """Contact and purchase details. Try-on photos and skin analyses are never shown to staff."""

    full_name = serializers.CharField(source="profile.full_name")
    email = serializers.CharField(source="profile.email")
    phone = serializers.CharField(source="profile.phone")
    is_active = serializers.BooleanField(source="profile.is_active")
    order_count = serializers.IntegerField()
    request_count = serializers.IntegerField()
    last_order_at = serializers.DateTimeField()
    total_spent = serializers.SerializerMethodField()

    class Meta:
        model = Customer
        fields = ["id", "full_name", "email", "phone", "address", "is_active", "order_count", "request_count", "last_order_at", "total_spent",
                  "created_at"]

    def get_total_spent(self, customer) -> str | None:
        if not self.context["request"].user.has_perm("transactions.view"):
            return None
        return f"{customer.payments - customer.refunds:.2f}"


class CustomerViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    access = "customers.view"
    serializer_class = CustomerSerializer
    queryset = Customer.objects.none()

    def get_queryset(self):
        rows = Customer.objects.select_related("profile").filter(Q(profile__role__is_staff=False) | Q(orders__isnull=False)).annotate(
            order_count=Count("orders", distinct=True), request_count=Count("custom_requests", distinct=True),
            last_order_at=Max("orders__created_at"), payments=_paid("payment"), refunds=_paid("refund"))
        if search := self.request.query_params.get("search", "").strip():
            rows = rows.filter(Q(profile__full_name__icontains=search) | Q(profile__email__icontains=search) 
                               | Q(profile__phone__icontains=search))
        return rows.order_by("-created_at")

    @extend_schema(parameters=[OpenApiParameter("search")])
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)
