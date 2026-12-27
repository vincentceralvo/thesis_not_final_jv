from django.db import transaction
from django.db.models import F, Q
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.response import Response

from common.api import DomainError
from common.audit import audit
from common.params import get_choice, get_uuids, in_dates
from products.models import Product

from .models import Stock, StockMovement
from .serializers import MovementCreateSerializer, MovementSerializer, StockSerializer
from .services import move_stock


class StockViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    """Stock of ready-made variants."""

    access = {"list": "inventory.view", "*": "inventory.manage"}
    serializer_class = StockSerializer
    queryset = Stock.objects.none()

    def get_queryset(self):
        params = self.request.query_params
        rows = Stock.objects.select_related("variant__product", "variant__color", "variant__size").filter(
            variant__product__product_type=Product.READY_MADE).exclude(variant__product__status=Product.ARCHIVED)
        for word in params.get("search", "").split()[:8]:
            rows = rows.filter(Q(variant__product__name__icontains=word) | Q(variant__sku__icontains=word)
                               | Q(variant__color__name__icontains=word))
        level = get_choice(params, "level", ["low", "out"])
        if level == "low":
            rows = rows.filter(quantity__lte=F("low_stock_threshold"))
        elif level == "out":
            rows = rows.filter(quantity=0)
        return rows.order_by("variant__product__name", "variant__color__name", "variant__size__sort_order")

    @extend_schema(parameters=[OpenApiParameter("search"), OpenApiParameter("level", enum=["low", "out"])])
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)

    @extend_schema(request=StockSerializer, responses=StockSerializer, summary="Set the low-stock threshold")
    def partial_update(self, request, pk=None):
        stock = self.get_object()
        serializer = self.get_serializer(stock, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            Stock.objects.filter(pk=stock.pk).update(**serializer.validated_data)
            audit(request, "inventory.threshold", stock, serializer.validated_data)
        return Response(self.get_serializer(self.get_object()).data)


class MovementViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    access = {"list": "inventory.view", "create": "inventory.manage"}
    serializer_class = MovementSerializer
    queryset = StockMovement.objects.none()

    def get_queryset(self):
        params = self.request.query_params
        rows = StockMovement.objects.select_related("variant__product", "variant__color", "variant__size", "staff", "order")
        if variant := get_uuids(params, "variant"):
            rows = rows.filter(variant__in=variant)
        if kind := params.get("type"):
            rows = rows.filter(movement_type=kind)
        if search := params.get("search", "").strip():
            rows = rows.filter(Q(variant__product__name__icontains=search) | Q(variant__sku__icontains=search)
                               | Q(order__order_number__icontains=search) | Q(reason__icontains=search))
        return in_dates(rows, params)

    @extend_schema(request=MovementCreateSerializer, responses={201: MovementSerializer},
                   summary="Record stock in, stock out, or a counted quantity")
    def create(self, request):
        serializer = MovementCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        kind, change = data["movement_type"], data["quantity"]
        with transaction.atomic():
            stock = Stock.objects.select_for_update().filter(variant=data["variant"]).first()
            current = stock.quantity if stock else 0
            if kind == StockMovement.STOCK_OUT:
                change = -change
            elif kind == StockMovement.ADJUSTMENT:
                change -= current
                if change == 0:
                    raise DomainError(f"The recorded stock is already {current}.", "no_change")
            if current + change < 0:
                raise DomainError(f"Only {current} in stock.", "insufficient_stock")
            movement = move_stock(data["variant"].id, change, kind, data["reason"], request.user.id)
            audit(request, f"inventory.{kind}", movement, {"sku": data["variant"].sku, "change": change, "reason": data["reason"]})
        return Response(MovementSerializer(self.get_queryset().get(pk=movement.pk)).data, status=status.HTTP_201_CREATED)
