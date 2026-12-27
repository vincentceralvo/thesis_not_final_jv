"""Every order change goes through this module, so stock, production and history always move together."""
from datetime import timedelta
from decimal import Decimal

from django.db import transaction
from django.db.models import Max
from django.utils import timezone

from common.api import DomainError
from common.db import acting
from inventory.services import return_for_order, take_for_order
from production.models import ProductionJob
from products.models import Product, Variant

from .models import CustomRequest, Order, OrderItem

O = Order  # noqa: E741
_MADE = {
    O.PENDING: (O.CONFIRMED,), O.CONFIRMED: (O.IN_PRODUCTION,), O.IN_PRODUCTION: (O.QUALITY_CHECKING,),
    O.QUALITY_CHECKING: (O.READY, O.IN_PRODUCTION), O.READY: (O.COMPLETED,),
}
_READY = {O.PENDING: (O.CONFIRMED,), O.CONFIRMED: (O.QUALITY_CHECKING, O.READY), O.QUALITY_CHECKING: (O.READY,), O.READY: (O.COMPLETED,)}
_JOB_STATUS = {O.IN_PRODUCTION: ProductionJob.IN_PROGRESS, O.QUALITY_CHECKING: ProductionJob.QUALITY_CHECK,
               O.READY: ProductionJob.DONE, O.CANCELLED: ProductionJob.CANCELLED}


def next_statuses(order):
    if order.status in (O.COMPLETED, O.CANCELLED):
        return []
    steps = (_READY if order.order_type == O.READY_MADE else _MADE)[order.status]
    return [*steps, O.CANCELLED]


def place_order(user, items, note="", idempotency_key=None):
    """Create a pending order from catalog variants. Stock is taken when staff confirm it."""
    with acting(user):
        if idempotency_key:
            existing = Order.objects.filter(customer_id=user.customer_id, idempotency_key=idempotency_key).first()
            if existing:
                return existing
        wanted = {}
        for item in items:
            wanted[item["variant_id"]] = wanted.get(item["variant_id"], 0) + item["quantity"]
        variants = {v.id: v for v in Variant.objects.select_related("product__category", "color", "size", "stock").filter(
            id__in=wanted, is_active=True, product__in=Product.objects.published())}
        lines, made = [], False
        for variant_id, quantity in wanted.items():
            variant = variants.get(variant_id)
            if variant is None:
                raise DomainError("An item in your bag is no longer available. Remove it and try again.", "unavailable",
                                  details={"variant_id": str(variant_id)})
            product = variant.product
            if product.product_type == Product.MADE_TO_ORDER:
                made = True
            elif variant.stock.quantity < quantity:
                raise DomainError(f"Only {variant.stock.quantity} left of {product.name}, {variant.color.name}, {variant.size.name}.",
                                  "insufficient_stock", details={"variant_id": str(variant_id), "in_stock": variant.stock.quantity})
            lines.append(OrderItem(product=product, variant=variant, product_name=product.name, color_name=variant.color.name,
                                   color_hex=variant.color.hex, size_name=variant.size.name, unit_price=product.price,
                                   unit_cost=product.cost_price, quantity=quantity))
        order = Order.objects.create(customer_id=user.customer_id, order_type=O.MADE_TO_ORDER if made else O.READY_MADE,
                                     total=sum((i.unit_price * i.quantity for i in lines), Decimal(0)), customer_note=note,
                                     idempotency_key=idempotency_key)
        for line in lines:
            line.order = order
        OrderItem.objects.bulk_create(lines)
    return order


def change_status(user, order_id, status, note=""):
    """Move an order one allowed step, with the stock and production effects of that step."""
    with acting(user, note):
        order = Order.objects.select_for_update().get(pk=order_id)
        if status == order.status:
            raise DomainError(f"This order is already {status.replace('_', ' ')}.", "no_change")
        if status not in next_statuses(order):
            raise DomainError(f"An order can't go from {order.status.replace('_', ' ')} to {status.replace('_', ' ')}.", "invalid_transition")
        if status == O.CANCELLED and not note.strip():
            raise DomainError("Give a reason for cancelling.", "reason_required", 400)
        now, previous = timezone.now(), order.status
        order.status = status
        if status == O.CONFIRMED:
            take_for_order(order, user.id)
            order.confirmed_at = now
            if order.order_type != O.READY_MADE:
                days = order.items.aggregate(days=Max("product__production_days"))["days"]
                request = CustomRequest.objects.filter(order=order).first()
                due = request.needed_by if request and request.needed_by else timezone.localdate() + timedelta(days=days or 14)
                ProductionJob.objects.create(order=order, due_date=due)
        elif status == O.COMPLETED:
            order.completed_at = now
        elif status == O.CANCELLED:
            order.cancelled_at, order.cancellation_reason = now, note.strip()
            if previous != O.PENDING:
                return_for_order(order, user.id)
        order.save()
        _sync_job(order, now)
    return order


def _sync_job(order, now):
    status = _JOB_STATUS.get(order.status)
    job = ProductionJob.objects.select_for_update().filter(order=order).first()
    if not job or not status or job.status == status:
        return
    job.status = status
    if status == ProductionJob.IN_PROGRESS:
        job.started_at = job.started_at or now
        job.completed_at = None
    elif status == ProductionJob.DONE:
        job.started_at = job.started_at or now
        job.progress, job.completed_at = 100, now
    job.save()


def accept_quote(user, request_id):
    """The customer accepts a quote, which turns the request into a pending order."""
    with acting(user):
        request = CustomRequest.objects.select_for_update().get(pk=request_id, customer_id=user.customer_id)
        if request.status != CustomRequest.QUOTED:
            raise DomainError("There is no open quote to accept.", "invalid_transition")
        order = Order.objects.create(customer_id=user.customer_id, order_type=O.CUSTOM, total=request.quoted_price * request.quantity)
        OrderItem.objects.create(order=order, product=request.product, product_name=request.title, color_name=request.color_note,
                                 size_name=request.size_note, unit_price=request.quoted_price, quantity=request.quantity)
        request.order, request.status = order, CustomRequest.ACCEPTED
        request.save()
    return request


@transaction.atomic
def review_request(user, request_id, action, price=None, response=""):
    request = CustomRequest.objects.select_for_update().get(pk=request_id)
    if request.status not in (CustomRequest.SUBMITTED, CustomRequest.UNDER_REVIEW, CustomRequest.QUOTED):
        raise DomainError(f"This request is already {request.status}.", "invalid_transition")
    request.status = action
    if action == CustomRequest.QUOTED:
        request.quoted_price = price
    if response:
        request.staff_response = response
    request.reviewed_by_id = user.id
    request.save()
    return request
