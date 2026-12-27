from common.api import DomainError
from products.models import Product

from .models import Stock, StockMovement


def move_stock(variant_id, change, movement_type, reason, staff_id, order=None):
    """The only way stock changes. The database applies the change, under a row lock, and refuses to go below zero."""
    movement = StockMovement.objects.create(variant_id=variant_id, quantity_change=change, movement_type=movement_type, reason=reason,
                                            staff_id=staff_id, order=order)
    movement.refresh_from_db(fields=["quantity_after"])
    return movement


def _ready_made_items(order):
    return order.items.filter(variant__isnull=False, product__product_type=Product.READY_MADE).order_by("variant_id")


def take_for_order(order, staff_id):
    """Take stock for every ready-made item. Rows are locked in one fixed order, so two orders can't deadlock."""
    items = list(_ready_made_items(order))
    stock = {s.variant_id: s.quantity for s in Stock.objects.select_for_update().filter(
        variant__in=[i.variant_id for i in items]).order_by("variant_id")}
    short = [{"item": f"{i.product_name}, {i.color_name}, {i.size_name}", "ordered": i.quantity, "in_stock": stock.get(i.variant_id, 0)}
             for i in items if stock.get(i.variant_id, 0) < i.quantity]
    if short:
        first = short[0]
        raise DomainError(f"Not enough stock for {first['item']}: {first['ordered']} ordered, {first['in_stock']} left.",
                          "insufficient_stock", details={"items": short})
    for item in items:
        move_stock(item.variant_id, -item.quantity, StockMovement.ORDER_CONFIRMED, f"Order {order.order_number} confirmed", staff_id, order)


def return_for_order(order, staff_id):
    for taken in order.stock_movements.filter(movement_type=StockMovement.ORDER_CONFIRMED).order_by("variant_id"):
        move_stock(taken.variant_id, -taken.quantity_change, StockMovement.ORDER_CANCELLED, f"Order {order.order_number} cancelled",
                   staff_id, order)
