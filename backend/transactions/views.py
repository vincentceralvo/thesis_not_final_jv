from django.db import transaction
from django.db.models import Q
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from common.audit import audit
from common.params import get_choice, get_uuids, in_dates

from . import services
from .models import Transaction
from .serializers import AdjustSerializer, PurchaseSerializer, RecordSerializer, TransactionSerializer


class PurchaseViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    """The signed-in customer's own transaction records."""

    access = "customer"
    serializer_class = PurchaseSerializer
    queryset = Transaction.objects.none()

    def get_queryset(self):
        rows = Transaction.objects.select_related("order").filter(order__customer=self.request.user.customer_id, amount__gt=0)
        return in_dates(rows, self.request.query_params, "paid_at")


class TransactionViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    access = {"list": "transactions.view", "retrieve": "transactions.view", "*": "transactions.manage"}
    serializer_class = TransactionSerializer
    queryset = Transaction.objects.none()

    def get_queryset(self):
        params = self.request.query_params
        rows = Transaction.objects.select_related("order__customer__profile", "recorded_by").prefetch_related("adjustments__adjusted_by")
        if search := params.get("search", "").strip():
            rows = rows.filter(Q(transaction_number__icontains=search) | Q(order__order_number__icontains=search)
                               | Q(order__customer__profile__full_name__icontains=search) | Q(reference__icontains=search))
        if value := get_choice(params, "type", Transaction.TYPES):
            rows = rows.filter(transaction_type=value)
        if value := get_choice(params, "method", Transaction.METHODS):
            rows = rows.filter(payment_method=value)
        if value := get_uuids(params, "order"):
            rows = rows.filter(order__in=value)
        if value := get_uuids(params, "customer"):
            rows = rows.filter(order__customer__in=value)
        return in_dates(rows, params, "paid_at")

    @extend_schema(parameters=[OpenApiParameter(n) for n in ("search", "type", "method", "order", "customer", "date_from", "date_to")])
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)

    @extend_schema(request=RecordSerializer, responses={201: TransactionSerializer}, summary="Record a payment or refund taken in person")
    def create(self, request):
        serializer = RecordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            row = services.record(request.user, **serializer.validated_data)
            audit(request, f"transaction.{row.transaction_type}", row, {"order": row.order.order_number, "amount": row.original_amount})
        return Response(TransactionSerializer(self.get_queryset().get(pk=row.pk)).data, status=status.HTTP_201_CREATED)

    @extend_schema(request=AdjustSerializer, responses=TransactionSerializer, summary="Correct an amount. The original stays on record.")
    @action(detail=True, methods=["post"])
    def adjust(self, request, pk=None):
        serializer = AdjustSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            row = services.adjust(request.user, self.get_object().pk, **serializer.validated_data)
            audit(request, "transaction.adjust", row, {"from": row.amount, "to": serializer.validated_data["new_amount"],
                                                       "reason": serializer.validated_data["reason"]})
        return Response(TransactionSerializer(self.get_queryset().get(pk=pk)).data)
