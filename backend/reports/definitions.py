"""Every report: its filters, columns, rows and summary. The page, the CSV and the PDF are all built from these."""

from dataclasses import dataclass, field
from datetime import timedelta

from django.db.models import Count, F, Min, Q, Sum
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from common.params import get_choice, get_date
from orders.models import Order
from production.models import ProductionJob
from transactions.models import Transaction

from . import figures
from .figures import between

EXPORT_LIMIT = {"csv": 20_000, "pdf": 2_000}


@dataclass
class Result:
    rows: list | object  # a list, or a queryset with `to_row`
    summary: list  # (label, value, kind)
    to_row: object = None
    chart: list | None = None  # rows for the chart, when it does not simply show the table rows
    note: str = ""


@dataclass
class Report:
    key: str
    title: str
    description: str
    columns: list  # (key, label, kind); kind: text | money | number | date | datetime | percent | status
    build: object
    dates: bool = True
    default_days: int | None = None  # None: from the first record
    search: str = ""
    choices: dict = field(default_factory=dict)  # filter name -> (label, options, default)
    chart: tuple | None = None  # (form, label key, value key, value kind, title)


def _search(rows, text, *fields):
    for word in text.split()[:8]:
        query = Q()
        for name in fields:
            query |= Q(**{f"{name}__icontains": word})
        rows = rows.filter(query)
    return rows


# ---------- sales ----------
def sales(f):
    group = f["group"] or "day"
    first = f["start"] or timezone.localtime(Transaction.objects.aggregate(d=Min("paid_at"))["d"] or timezone.now()).date()
    last = f["end"] or timezone.localdate()
    if group == "day" and (last - first).days > 1100:
        raise ValidationError({"group": ["Choose weeks, months or years for more than three years."]})
    rows = figures.sales_by_period(first, last, group)
    totals = figures.money_in(figures.transactions(first, last))
    best = max(rows, key=lambda r: r["net"], default=None)
    return Result(
        rows,
        [
            ("Recorded sales", totals["net"], "money"),
            ("Payments", totals["payments"], "money"),
            ("Refunds", totals["refunds"], "money"),
            ("Transactions", totals["count"], "number"),
            (f"Best {group}", best["period"] if best and best["net"] > 0 else None, "date"),
        ],
        note="Recorded sales are payments minus refunds, by the day the money was taken.",
    )


# ---------- best sellers ----------
def best_sellers(f):
    rows = list(_search(figures.best_sellers(f["start"], f["end"]), f["search"], "name", "category"))
    units, revenue = sum(r["units"] for r in rows), sum(r["revenue"] for r in rows)
    for row in rows:
        row["share"] = round(100 * row["units"] / units, 1) if units else 0
    return Result(
        rows,
        [("Units sold", units, "number"), ("Value of items", revenue, "money"), ("Products sold", len(rows), "number")],
        chart=rows[:10],
        note="Counts items of confirmed orders that were not cancelled, by the day of confirmation.",
    )


# ---------- customer purchase histories ----------
def purchases(f):
    rows = Order.objects.filter(between("created_at", f["start"], f["end"])).exclude(status=Order.CANCELLED).select_related("customer__profile")
    rows = _search(rows, f["search"], "customer__profile__full_name", "customer__profile__email", "order_number")
    if f["status"]:
        rows = rows.filter(status=f["status"])
    totals = rows.aggregate(orders=Count("id"), customers=Count("customer", distinct=True), value=Sum("total"))
    paid = figures.money_in(Transaction.objects.filter(order__in=rows.order_by()))
    top = (
        rows.order_by()
        .values(name=F("customer__profile__full_name"), email=F("customer__profile__email"))
        .annotate(value=Sum("total"))
        .order_by("-value")[:10]
    )

    def to_row(order):
        paid_net = sum((t.amount if t.transaction_type == "payment" else -t.amount) for t in order.transactions.all())
        return {
            "customer": order.customer.profile.display_name,
            "email": order.customer.profile.email,
            "order": order.order_number,
            "date": order.created_at,
            "items": ", ".join(f"{i.quantity} × {i.product_name}" for i in order.items.all()),
            "status": order.status,
            "total": order.total,
            "paid": paid_net,
        }

    return Result(
        rows.prefetch_related("items", "transactions").order_by("customer__profile__full_name", "customer_id", "-created_at"),
        [
            ("Customers", totals["customers"], "number"),
            ("Orders", totals["orders"], "number"),
            ("Order value", totals["value"] or 0, "money"),
            ("Paid", paid["net"], "money"),
        ],
        to_row,
        chart=[{"customer": r["name"] or r["email"], "total": r["value"]} for r in top],
        note="Cancelled orders are left out.",
    )


# ---------- inventory ----------
def _stock_row(stock):
    variant = stock.variant
    level = "out_of_stock" if stock.quantity == 0 else "low" if stock.quantity <= stock.low_stock_threshold else "in_stock"
    return {
        "product": variant.product.name,
        "category": variant.product.category.name,
        "sku": variant.sku,
        "variant": f"{variant.color.name}, {variant.size.name}",
        "quantity": stock.quantity,
        "threshold": stock.low_stock_threshold,
        "level": level,
        "cost": stock.cost,
        "value": stock.worth,
    }


def _stock(f, only_low=False):
    rows = figures.stock_rows().select_related("variant__product__category", "variant__color", "variant__size")
    rows = _search(rows, f["search"], "variant__product__name", "variant__sku", "variant__color__name", "variant__product__category__name")
    if only_low:
        rows = rows.filter(quantity__lte=F("low_stock_threshold"))
    level = f.get("level")
    if level:
        rows = rows.filter({"out_of_stock": Q(quantity=0), "low": figures.LOW, "in_stock": Q(quantity__gt=F("low_stock_threshold"))}[level])
    return rows


def inventory(f):
    rows = _stock(f)
    total = figures.stock_summary(rows)
    chart = rows.order_by().values(category=F("variant__product__category__name")).annotate(quantity=Sum("quantity")).order_by("-quantity")
    note = "The stock at this moment. Value is quantity times cost price."
    if total["no_cost"]:
        note += f" {total['no_cost']} items in stock have no cost price, so they add nothing to the value."
    return Result(
        rows.order_by("variant__product__name", "variant__color__name", "variant__size__sort_order"),
        [
            ("Units in stock", total["units"], "number"),
            ("Inventory value", total["value"], "money"),
            ("Variants", total["variants"], "number"),
            ("Low", total["low"], "number"),
            ("Out of stock", total["out"], "number"),
        ],
        _stock_row,
        chart=list(chart),
        note=note,
    )


def low_stock(f):
    rows = _stock(f, only_low=True)
    total = figures.stock_summary(rows)
    return Result(
        rows.order_by("quantity", "variant__product__name", "variant__color__name", "variant__size__sort_order"),
        [("Low", total["low"], "number"), ("Out of stock", total["out"], "number")],
        _stock_row,
        note="Variants at or below their own low-stock limit, at this moment.",
    )


# ---------- orders ----------
def order_status(f):
    rows = Order.objects.filter(between("created_at", f["start"], f["end"])).select_related("customer__profile")
    rows = _search(rows, f["search"], "order_number", "customer__profile__full_name", "customer__profile__email")
    for name, column in (("type", "order_type"), ("payment", "payment_status")):
        if f[name]:
            rows = rows.filter(**{column: f[name]})
    if f["status"]:
        rows = rows.filter(status=f["status"])
    counts = figures.order_counts(rows)
    done, cancelled = counts["completed"], counts["cancelled"]
    total = sum(counts.values())

    def to_row(order):
        return {
            "order": order.order_number,
            "date": order.created_at,
            "customer": order.customer.profile.display_name,
            "type": order.order_type,
            "status": order.status,
            "payment": order.payment_status,
            "total": order.total,
        }

    return Result(
        rows.order_by("-created_at"),
        [
            ("Orders", total, "number"),
            ("Open", total - done - cancelled, "number"),
            ("Completed", done, "number"),
            ("Cancelled", cancelled, "number"),
            ("Order value", rows.exclude(status="cancelled").aggregate(v=Sum("total"))["v"] or 0, "money"),
        ],
        to_row,
        chart=[{"status": k, "orders": v} for k, v in counts.items()],
        note="Order value leaves out cancelled orders.",
    )


# ---------- production ----------
def production(f):
    today = timezone.localdate()
    rows = ProductionJob.objects.filter(between("created_at", f["start"], f["end"])).select_related("order__customer__profile")
    rows = _search(rows, f["search"], "order__order_number", "order__customer__profile__full_name")
    if f["job"]:
        rows = rows.filter(status=f["job"])
    counts = dict(rows.order_by().values_list("status").annotate(Count("id")))
    late = Q(due_date__lt=today, status__in=ProductionJob.OPEN)

    def to_row(job):
        return {
            "order": job.order.order_number,
            "customer": job.order.customer.profile.display_name,
            "status": job.status,
            "progress": job.progress,
            "due": job.due_date,
            "late": "Yes" if job.due_date and job.due_date < today and job.status in job.OPEN else "No",
            "staff": ", ".join(a.staff.display_name for a in job.assignments.all() if a.unassigned_at is None),
            "started": job.started_at,
            "finished": job.completed_at,
        }

    return Result(
        rows.prefetch_related("assignments__staff").order_by(F("due_date").asc(nulls_last=True), "created_at"),
        [
            ("Jobs", sum(counts.values()), "number"),
            ("Open", sum(counts.get(s, 0) for s in ProductionJob.OPEN), "number"),
            ("Finished", counts.get("done", 0), "number"),
            ("Late", rows.filter(late).count(), "number"),
        ],
        to_row,
        chart=[{"status": s, "jobs": counts.get(s, 0)} for s in ProductionJob.STATUSES],
        note="Dates are when the job was created.",
    )


# ---------- transactions ----------
def transactions(f):
    rows = figures.transactions(f["start"], f["end"]).select_related("order__customer__profile", "recorded_by")
    rows = _search(rows, f["search"], "transaction_number", "order__order_number", "order__customer__profile__full_name", "reference")
    for name, column in (("kind", "transaction_type"), ("method", "payment_method")):
        if f[name]:
            rows = rows.filter(**{column: f[name]})
    totals = figures.money_in(rows)
    chart = (
        rows.filter(transaction_type="payment").order_by().values(method=F("payment_method")).annotate(amount=Sum("amount")).order_by("-amount")
    )

    def to_row(t):
        return {
            "number": t.transaction_number,
            "date": t.paid_at,
            "order": t.order.order_number,
            "customer": t.order.customer.profile.display_name,
            "type": t.transaction_type,
            "method": t.payment_method,
            "reference": t.reference,
            "amount": -t.amount if t.transaction_type == "refund" else t.amount,
            "adjusted": "Yes" if t.amount != t.original_amount else "No",
            "by": t.recorded_by.display_name,
        }

    return Result(
        rows.order_by("-paid_at", "-created_at"),
        [
            ("Net", totals["net"], "money"),
            ("Payments", totals["payments"], "money"),
            ("Refunds", totals["refunds"], "money"),
            ("Transactions", totals["count"], "number"),
        ],
        to_row,
        chart=list(chart),
        note="Refunds are negative. Voided records stay in the list with an amount of 0 and are not counted.",
    )


STOCK_COLUMNS = [
    ("product", "Product", "text"),
    ("variant", "Color and size", "text"),
    ("sku", "SKU", "text"),
    ("category", "Category", "text"),
    ("quantity", "In stock", "number"),
    ("threshold", "Low at", "number"),
    ("level", "Level", "status"),
]
ORDER_STATUSES = ("Status", Order.STATUSES, "")
REPORTS = {
    r.key: r
    for r in (
        Report(
            "sales",
            "Sales",
            "Recorded sales by day, week, month or year.",
            [
                ("period", "Period starting", "date"),
                ("payments", "Payments", "money"),
                ("refunds", "Refunds", "money"),
                ("net", "Recorded sales", "money"),
                ("count", "Transactions", "number"),
            ],
            sales,
            default_days=30,
            choices={"group": ("Show by", ("day", "week", "month", "year"), "day")},
            chart=("line", "period", "net", "money", "Recorded sales"),
        ),
        Report(
            "best-sellers",
            "Best-selling products",
            "Products ranked by units sold.",
            [
                ("name", "Product", "text"),
                ("category", "Category", "text"),
                ("units", "Units", "number"),
                ("share", "Share of units", "percent"),
                ("orders", "Orders", "number"),
                ("revenue", "Value", "money"),
            ],
            best_sellers,
            default_days=30,
            search="Search products",
            chart=("bar", "name", "units", "number", "Units sold, top 10"),
        ),
        Report(
            "purchases",
            "Customer purchase histories",
            "Every order of each customer, with what was paid.",
            [
                ("customer", "Customer", "text"),
                ("email", "Email", "text"),
                ("order", "Order", "text"),
                ("date", "Date", "date"),
                ("items", "Items", "text"),
                ("status", "Status", "status"),
                ("total", "Total", "money"),
                ("paid", "Paid", "money"),
            ],
            purchases,
            default_days=30,
            search="Search by customer or order",
            choices={"status": ("Status", [s for s in Order.STATUSES if s != "cancelled"], "")},
            chart=("bar", "customer", "total", "money", "Order value, top 10 customers"),
        ),
        Report(
            "inventory",
            "Inventory",
            "What is in stock now, and what it is worth.",
            [*STOCK_COLUMNS, ("cost", "Unit cost", "money"), ("value", "Value", "money")],
            inventory,
            dates=False,
            search="Search by product, SKU, color or category",
            choices={"level": ("Level", ("in_stock", "low", "out_of_stock"), "")},
            chart=("bar", "category", "quantity", "number", "Units in stock by category"),
        ),
        Report(
            "low-stock",
            "Low stock",
            "Variants to restock soon.",
            STOCK_COLUMNS,
            low_stock,
            dates=False,
            search="Search by product, SKU, color or category",
        ),
        Report(
            "order-status",
            "Order status",
            "Orders by where they are now.",
            [
                ("order", "Order", "text"),
                ("date", "Placed on", "date"),
                ("customer", "Customer", "text"),
                ("type", "Type", "status"),
                ("status", "Status", "status"),
                ("payment", "Payment", "status"),
                ("total", "Total", "money"),
            ],
            order_status,
            default_days=30,
            search="Search by order or customer",
            choices={
                "status": ORDER_STATUSES,
                "type": ("Type", Order.TYPES, ""),
                "payment": ("Payment", ("unpaid", "partially_paid", "paid", "refunded"), ""),
            },
            chart=("bar", "status", "orders", "number", "Orders by status"),
        ),
        Report(
            "production",
            "Production progress",
            "Made-to-order and custom jobs, with progress and due dates.",
            [
                ("order", "Order", "text"),
                ("customer", "Customer", "text"),
                ("status", "Status", "status"),
                ("progress", "Progress", "percent"),
                ("due", "Due", "date"),
                ("late", "Late", "text"),
                ("staff", "Assigned to", "text"),
                ("started", "Started", "date"),
                ("finished", "Finished", "date"),
            ],
            production,
            default_days=90,
            search="Search by order or customer",
            choices={"job": ("Status", ProductionJob.STATUSES, "")},
            chart=("bar", "status", "jobs", "number", "Jobs by status"),
        ),
        Report(
            "transactions",
            "Transactions",
            "Payments and refunds recorded by staff.",
            [
                ("number", "Record", "text"),
                ("date", "Date", "datetime"),
                ("order", "Order", "text"),
                ("customer", "Customer", "text"),
                ("type", "Type", "status"),
                ("method", "Method", "status"),
                ("reference", "Reference", "text"),
                ("adjusted", "Corrected", "text"),
                ("by", "Recorded by", "text"),
                ("amount", "Amount", "money"),
            ],
            transactions,
            default_days=30,
            search="Search by record, order, customer or reference",
            choices={"kind": ("Type", Transaction.TYPES, ""), "method": ("Method", Transaction.METHODS, "")},
            chart=("bar", "method", "amount", "money", "Payments by method"),
        ),
    )
}


def read_filters(report, params):
    """Checked filter values from the query string."""
    today = timezone.localdate()
    f = {"start": None, "end": None, "search": params.get("search", "").strip()[:100] if report.search else ""}
    if report.dates:
        f["start"], f["end"] = get_date(params, "date_from"), get_date(params, "date_to")
        if not f["start"] and not f["end"] and params.get("all") != "true" and report.default_days:
            f["start"], f["end"] = today - timedelta(days=report.default_days - 1), today
        if f["start"] and f["end"] and f["start"] > f["end"]:
            raise ValidationError({"date_from": ["The first day must not be after the last day."]})
    for name, (_, options, default) in report.choices.items():
        f[name] = get_choice(params, name, options) or default
    return f
