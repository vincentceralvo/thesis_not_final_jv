"""The business figures shared by the dashboard and the reports, so both always show the same numbers.

Recorded sales   payments minus refunds, after corrections, by the day the money was taken
Units sold       items of orders that were confirmed and not cancelled, by the day of confirmation
Inventory value  stock quantity times cost price; products without a cost price are left out and counted
Days start and end in the business time zone (BUSINESS_TIME_ZONE).
"""

from datetime import timedelta
from decimal import Decimal

from django.db.models import Case, CharField, Count, DecimalField, F, Q, Sum, Value, When
from django.db.models.functions import Coalesce, TruncDate, TruncMonth, TruncWeek, TruncYear
from django.utils import timezone

from inventory.models import Stock
from orders.models import Order, OrderItem
from products.models import Product
from transactions.models import Transaction

MONEY = DecimalField(max_digits=16, decimal_places=2)
ZERO = Value(Decimal(0), output_field=MONEY)
GROUPS = {"day": TruncDate, "week": TruncWeek, "month": TruncMonth, "year": TruncYear}


def between(field, start, end):
    """A filter for local days, both included. Either end may be open."""
    query = Q()
    if start:
        query &= Q(**{f"{field}__date__gte": start})
    if end:
        query &= Q(**{f"{field}__date__lte": end})
    return query


def money_in(rows):
    """Payments, refunds and net of a set of transactions."""
    sums = rows.aggregate(
        payments=Coalesce(Sum("amount", filter=Q(transaction_type="payment")), ZERO, output_field=MONEY),
        refunds=Coalesce(Sum("amount", filter=Q(transaction_type="refund")), ZERO, output_field=MONEY),
        count=Count("id", filter=Q(amount__gt=0)),
    )
    return {**sums, "net": sums["payments"] - sums["refunds"]}


def transactions(start=None, end=None):
    return Transaction.objects.filter(between("paid_at", start, end))


def period_start(day, group):
    if group == "week":
        return day - timedelta(days=day.weekday())
    if group == "month":
        return day.replace(day=1)
    return day.replace(month=1, day=1) if group == "year" else day


def next_period(day, group):
    if group == "month":
        return (day + timedelta(days=32)).replace(day=1)
    if group == "year":
        return day.replace(year=day.year + 1)
    return day + timedelta(days=7 if group == "week" else 1)


def sales_by_period(start, end, group):
    """One row for every period between two days, including periods without sales."""
    rows = {
        _day(r["period"]): r
        for r in transactions(start, end)
        .annotate(period=GROUPS[group]("paid_at"))
        .values("period")
        .order_by("period")
        .annotate(
            payments=Coalesce(Sum("amount", filter=Q(transaction_type="payment")), ZERO, output_field=MONEY),
            refunds=Coalesce(Sum("amount", filter=Q(transaction_type="refund")), ZERO, output_field=MONEY),
            count=Count("id", filter=Q(amount__gt=0)),
        )
    }
    result, day = [], period_start(start, group)
    while day <= end:
        found = rows.get(day, {"payments": Decimal(0), "refunds": Decimal(0), "count": 0})
        result.append(
            {
                "period": day,
                "payments": found["payments"],
                "refunds": found["refunds"],
                "net": found["payments"] - found["refunds"],
                "count": found["count"],
            }
        )
        day = next_period(day, group)
    return result


def _day(value):
    return timezone.localtime(value).date() if hasattr(value, "tzinfo") and hasattr(value, "hour") else value


def best_sellers(start=None, end=None):
    """Products by units sold. Custom work has no product, so it is one line."""
    items = OrderItem.objects.filter(between("order__confirmed_at", start, end), order__confirmed_at__isnull=False).exclude(
        order__status=Order.CANCELLED
    )
    return (
        items.values(
            "product_id",
            name=Case(When(product=None, then=Value("Custom work")), default=F("product__name"), output_field=CharField()),
            category=Coalesce("product__category__name", Value("Custom")),
        )
        .annotate(units=Sum("quantity"), orders=Count("order", distinct=True), revenue=Sum("line_total"))
        .order_by("-units", "-revenue", "name")
    )


def stock_rows():
    return (
        Stock.objects.filter(variant__is_active=True, variant__product__product_type=Product.READY_MADE)
        .exclude(variant__product__status=Product.ARCHIVED)
        .annotate(cost=F("variant__product__cost_price"), worth=F("quantity") * F("variant__product__cost_price"))
    )


LOW = Q(quantity__gt=0, quantity__lte=F("low_stock_threshold"))


def stock_summary(rows=None):
    rows = stock_rows() if rows is None else rows
    return rows.aggregate(
        variants=Count("id"),
        units=Coalesce(Sum("quantity"), 0),
        value=Coalesce(Sum("worth"), ZERO, output_field=MONEY),
        out=Count("id", filter=Q(quantity=0)),
        low=Count("id", filter=LOW),
        no_cost=Count("id", filter=Q(cost=None, quantity__gt=0)),
    )


def order_counts(rows=None):
    """Orders per status, with zero for statuses that have none."""
    rows = Order.objects.all() if rows is None else rows
    found = dict(rows.order_by().values_list("status").annotate(Count("id")))
    return {status: found.get(status, 0) for status in Order.STATUSES}
