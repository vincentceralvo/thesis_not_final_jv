import uuid

from django.db import transaction
from django.db.models import Q
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from common import storage
from common.api import DomainError
from common.audit import audit
from common.images import clean_image
from common.params import get_choice, get_uuids, in_dates
from products.views import IMAGE_UPLOAD

from . import services
from .models import CustomRequest, CustomRequestImage, Order
from .serializers import (
    CancelSerializer,
    CustomRequestSerializer,
    OrderDetailSerializer,
    OrderListSerializer,
    PlaceOrderSerializer,
    ReviewSerializer,
    StaffCustomRequestSerializer,
    StaffOrderDetailSerializer,
    StaffOrderListSerializer,
    StatusSerializer,
)

ORDER_FILTERS = [OpenApiParameter(n) for n in ("search", "status", "payment_status", "type", "customer", "date_from", "date_to")]


def order_rows(detail):
    rows = Order.objects.select_related("customer__profile", "production_job", "custom_request").prefetch_related(
        "items__product__images", "transactions")
    return rows.prefetch_related("history__changed_by", "production_job__updates") if detail else rows


def valid(serializer_class, request):
    serializer = serializer_class(data=request.data)
    serializer.is_valid(raise_exception=True)
    return serializer.validated_data


class OrderViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """The signed-in customer's own orders."""

    access = "customer"
    queryset = Order.objects.none()

    def get_serializer_class(self):
        return OrderListSerializer if self.action == "list" else OrderDetailSerializer

    def get_queryset(self):
        rows = order_rows(self.action != "list").filter(customer_id=self.request.user.customer_id)
        if value := get_choice(self.request.query_params, "status", Order.STATUSES):
            rows = rows.filter(status=value)
        return rows

    @extend_schema(request=PlaceOrderSerializer, responses={201: OrderDetailSerializer})
    def create(self, request):
        data = valid(PlaceOrderSerializer, request)
        order = services.place_order(request.user, data["items"], data["customer_note"].strip(), data.get("idempotency_key"))
        return Response(OrderDetailSerializer(self.get_queryset().get(pk=order.pk)).data, status=status.HTTP_201_CREATED)

    @extend_schema(request=CancelSerializer, responses=OrderDetailSerializer, summary="Cancel an order that is still pending")
    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        reason = valid(CancelSerializer, request)["reason"]
        with transaction.atomic():
            order = Order.objects.select_for_update().get(pk=self.get_object().pk)
            if order.status != Order.PENDING:
                raise DomainError("The store has already confirmed this order. Contact the store to cancel it.", "invalid_transition")
            services.change_status(request.user, order.pk, Order.CANCELLED, reason)
        return Response(OrderDetailSerializer(self.get_object()).data)


class StaffOrderViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    access = {"list": "orders.view", "retrieve": "orders.view", "*": "orders.manage"}
    queryset = Order.objects.none()

    def get_serializer_class(self):
        return StaffOrderListSerializer if self.action == "list" else StaffOrderDetailSerializer

    def get_queryset(self):
        rows, params = order_rows(self.action != "list"), self.request.query_params
        if self.action != "list":
            return rows
        if search := params.get("search", "").strip():
            rows = rows.filter(Q(order_number__icontains=search) | Q(customer__profile__full_name__icontains=search)
                               | Q(customer__profile__email__icontains=search))
        if value := get_choice(params, "status", Order.STATUSES):
            rows = rows.filter(status=value)
        if value := get_choice(params, "payment_status", ["unpaid", "partially_paid", "paid", "refunded"]):
            rows = rows.filter(payment_status=value)
        if value := get_choice(params, "type", Order.TYPES):
            rows = rows.filter(order_type=value)
        if value := get_uuids(params, "customer"):
            rows = rows.filter(customer__in=value)
        return in_dates(rows, params)

    @extend_schema(parameters=ORDER_FILTERS)
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)

    @extend_schema(request=StatusSerializer, responses=StaffOrderDetailSerializer,
                   summary="Move an order to its next status. Confirming takes stock; cancelling returns it.")
    @action(detail=True, methods=["post"], url_path="status")
    def change_status(self, request, pk=None):
        data = valid(StatusSerializer, request)
        with transaction.atomic():
            order = services.change_status(request.user, pk, data["status"], data["note"])
            audit(request, f"order.{data['status']}", order, {"order_number": order.order_number, "note": data["note"]})
        return Response(StaffOrderDetailSerializer(self.get_object()).data)


class CustomRequestViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """The signed-in customer's own custom requests."""

    access = "customer"
    throttle_scope = None
    serializer_class = CustomRequestSerializer
    queryset = CustomRequest.objects.none()

    def get_queryset(self):
        return CustomRequest.objects.select_related("product", "order").prefetch_related("images").filter(
            customer_id=self.request.user.customer_id)

    def get_serializer_context(self):
        return super().get_serializer_context() | {"with_images": self.action != "list"}

    def _reply(self, pk, code=200):
        return Response(self.get_serializer(self.get_queryset().get(pk=pk)).data, status=code)

    def create(self, request):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        row = serializer.save(customer_id=request.user.customer_id)
        return self._reply(row.pk, status.HTTP_201_CREATED)

    @extend_schema(request=IMAGE_UPLOAD, responses=CustomRequestSerializer, summary="Attach a reference photo (at most 5)")
    @action(detail=True, methods=["post"], throttle_scope="upload")
    def images(self, request, pk=None):
        row = self.get_object()
        if row.status not in (CustomRequest.SUBMITTED, CustomRequest.UNDER_REVIEW):
            raise DomainError("Photos can only be added while the request is being reviewed.", "invalid_transition")
        if row.images.count() >= 5:
            raise DomainError("A request can have at most 5 photos.", "too_many_images")
        image = clean_image(request.FILES.get("image"))
        path = storage.upload(storage.CUSTOM_REFERENCES, f"{request.user.customer_id}/{row.id}/{uuid.uuid4()}.jpg", image.content)
        CustomRequestImage.objects.create(request=row, storage_path=path)
        return self._reply(row.pk, status.HTTP_201_CREATED)

    @extend_schema(request=None, responses=CustomRequestSerializer, summary="Accept the quote and create an order")
    @action(detail=True, methods=["post"])
    def accept(self, request, pk=None):
        return self._reply(services.accept_quote(request.user, self.get_object().pk).pk)

    @extend_schema(request=None, responses=CustomRequestSerializer)
    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        open_statuses = (CustomRequest.SUBMITTED, CustomRequest.UNDER_REVIEW, CustomRequest.QUOTED)
        if not self.get_queryset().filter(pk=self.get_object().pk, status__in=open_statuses).update(status=CustomRequest.CANCELLED):
            raise DomainError("This request can no longer be cancelled.", "invalid_transition")
        return self._reply(pk)


class StaffCustomRequestViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    access = {"list": "orders.view", "retrieve": "orders.view", "*": "orders.manage"}
    serializer_class = StaffCustomRequestSerializer
    queryset = CustomRequest.objects.none()

    def get_serializer_context(self):
        return super().get_serializer_context() | {"with_images": self.action != "list"}

    def get_queryset(self):
        params = self.request.query_params
        rows = CustomRequest.objects.select_related("product", "order", "customer__profile").prefetch_related("images")
        if search := params.get("search", "").strip():
            rows = rows.filter(Q(title__icontains=search) | Q(customer__profile__full_name__icontains=search)
                               | Q(customer__profile__email__icontains=search))
        if value := get_choice(params, "status", CustomRequest.STATUSES):
            rows = rows.filter(status=value)
        if value := get_uuids(params, "customer"):
            rows = rows.filter(customer__in=value)
        return in_dates(rows, params)

    @extend_schema(request=ReviewSerializer, responses=StaffCustomRequestSerializer, summary="Start review, quote a price, or reject")
    @action(detail=True, methods=["post"])
    def review(self, request, pk=None):
        data = valid(ReviewSerializer, request)
        with transaction.atomic():
            row = services.review_request(request.user, pk, data["action"], data.get("quoted_price"), data["staff_response"].strip())
            audit(request, f"custom_request.{data['action']}", row, {"title": row.title, "quoted_price": row.quoted_price})
        return Response(self.get_serializer(self.get_queryset().get(pk=pk)).data)
