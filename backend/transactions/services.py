from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from common.api import DomainError
from orders.models import Order

from .models import Transaction, TransactionAdjustment


def net_paid(order, exclude=None):
    rows = order.transactions.exclude(pk=exclude) if exclude else order.transactions.all()
    return sum((t.amount if t.transaction_type == Transaction.PAYMENT else -t.amount for t in rows), Decimal(0))


def _check(order, kind, amount, exclude=None):
    before = net_paid(order, exclude)
    if kind == Transaction.PAYMENT and before + amount > order.total:
        raise DomainError(f"This is more than the balance of {order.total - before:.2f}.", "exceeds_balance")
    if kind == Transaction.REFUND and amount > before:
        raise DomainError(f"Only {before:.2f} has been paid, so that is the most you can refund.", "refund_exceeds_payments")
    if kind == Transaction.PAYMENT and before + amount < 0:
        raise DomainError("Refunds were already given against this payment.", "refund_exceeds_payments")


@transaction.atomic
def record(user, order, transaction_type, amount, payment_method, reference="", paid_at=None, idempotency_key=None):
    order = Order.objects.select_for_update().get(pk=order.pk)
    if idempotency_key and (existing := Transaction.objects.filter(idempotency_key=idempotency_key).first()):
        return existing
    if transaction_type == Transaction.PAYMENT and order.status in (Order.PENDING, Order.CANCELLED):
        raise DomainError("Confirm the order before recording a payment." if order.status == Order.PENDING
                          else "This order is cancelled, so it can't take payments.", "invalid_order_status")
    _check(order, transaction_type, amount)
    return Transaction.objects.create(order=order, transaction_type=transaction_type, original_amount=amount, payment_method=payment_method,
                                      reference=reference, paid_at=paid_at or timezone.now(), recorded_by_id=user.id,
                                      idempotency_key=idempotency_key)


@transaction.atomic
def adjust(user, transaction_id, new_amount, reason):
    row = Transaction.objects.get(pk=transaction_id)
    order = Order.objects.select_for_update().get(pk=row.order_id)
    row.refresh_from_db()
    if new_amount == row.amount:
        raise DomainError("The new amount is the same as the current one.", "no_change")
    _check(order, row.transaction_type, new_amount, exclude=row.pk)
    TransactionAdjustment.objects.create(transaction=row, new_amount=new_amount, reason=reason, adjusted_by_id=user.id)
    return row
