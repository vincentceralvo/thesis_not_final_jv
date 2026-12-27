from datetime import timedelta

from django.db.models import Count
from django.http import Http404, HttpResponse
from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from common.api import DomainError, Pagination
from common.audit import audit
from common.models import SystemSetting
from common.params import get_date
from customers.models import Customer
from orders.models import Order
from orders.serializers import StaffOrderListSerializer
from production.models import ProductionJob
from products.models import Category, Product
from transactions.models import Transaction
from transactions.serializers import TransactionSerializer

from . import exports, figures
from .definitions import EXPORT_LIMIT, REPORTS, read_filters
from .models import GeneratedReport


def _change(now, before):
    return round(float((now - before) / before * 100), 1) if before else None


class DashboardView(APIView):
    """Figures for the admin home. Each section appears only for roles that may see the records behind it."""

    access = "dashboard.view"

    @extend_schema(
        parameters=[OpenApiParameter("date_from"), OpenApiParameter("date_to")],
        responses={200: dict},
        summary="Totals, charts and recent records, by the caller's permissions",
    )
    def get(self, request):
        can, today = request.user.has_perm, timezone.localdate()
        end = get_date(request.query_params, "date_to") or today
        start = get_date(request.query_params, "date_from") or end - timedelta(days=29)
        days = (end - start).days + 1
        if days < 1:
            raise ValidationError({"date_from": ["The first day must not be after the last day."]})
        if days > 3700:
            raise ValidationError({"date_from": ["Choose at most ten years."]})
        data = {"date_from": start, "date_to": end}
        if can("customers.view"):
            people = Customer.objects.filter(profile__role__is_staff=False)
            data["customers"] = {"total": people.count(), "new": people.filter(figures.between("created_at", start, end)).count()}
        if can("orders.view"):
            placed = Order.objects.filter(figures.between("created_at", start, end))
            rows = (
                Order.objects.select_related("customer__profile")
                .prefetch_related("items__product__images", "transactions")
                .order_by("-created_at")[:6]
            )
            data["orders"] = {
                "total": Order.objects.count(),
                "by_status": figures.order_counts(),
                "placed": placed.count(),
                "placed_by_status": figures.order_counts(placed),
                "recent": StaffOrderListSerializer(rows, many=True).data,
            }
            data["best_sellers"] = list(figures.best_sellers(start, end)[:6])
        if can("products.view"):
            data["products"] = {
                "total": Product.objects.exclude(status=Product.ARCHIVED).count(),
                "active": Product.objects.published().count(),
                "categories": list(
                    Category.objects.filter(products__status=Product.ACTIVE)
                    .annotate(count=Count("products"))
                    .order_by("-count", "name")
                    .values("name", "count")
                ),
            }
        if can("inventory.view"):
            data["inventory"] = figures.stock_summary()
        if can("transactions.view"):
            group = "day" if days <= 45 else "week" if days <= 200 else "month"
            now = figures.money_in(figures.transactions(start, end))
            before = figures.money_in(figures.transactions(start - timedelta(days=days), start - timedelta(days=1)))
            recent = (
                Transaction.objects.select_related("order__customer__profile", "recorded_by")
                .prefetch_related("adjustments__adjusted_by")
                .order_by("-paid_at", "-created_at")[:6]
            )
            data["sales"] = {
                **now,
                "change": _change(now["net"], before["net"]),
                "all_time": figures.money_in(figures.transactions())["net"],
                "group": group,
                "trend": [{"period": r["period"], "net": r["net"]} for r in figures.sales_by_period(start, end, group)],
                "recent": TransactionSerializer(recent, many=True).data,
            }
        if can("production.view"):
            jobs = ProductionJob.objects.filter(status__in=ProductionJob.OPEN)
            if not can("production.manage"):
                jobs = jobs.filter(assignments__staff=request.user.id, assignments__unassigned_at=None).distinct()
            counts = dict(jobs.order_by().values_list("status").annotate(Count("id", distinct=True)))
            data["production"] = {
                "mine": not can("production.manage"),
                "open": sum(counts.values()),
                "late": jobs.filter(due_date__lt=today).count(),
                "by_status": {s: counts.get(s, 0) for s in ProductionJob.OPEN},
            }
        return Response(data)


class ReportListView(APIView):
    access = "reports.view"

    @extend_schema(responses={200: dict}, summary="The available reports with their columns and filters")
    def get(self, request):
        return Response(
            [
                {
                    "key": r.key,
                    "title": r.title,
                    "description": r.description,
                    "dates": r.dates,
                    "search": r.search,
                    "columns": [{"key": k, "label": label, "kind": kind} for k, label, kind in r.columns],
                    "choices": [
                        {"name": n, "label": label, "options": options, "default": default} for n, (label, options, default) in r.choices.items()
                    ],
                }
                for r in REPORTS.values()
            ]
        )


FILTERS = [
    OpenApiParameter(n)
    for n in ("date_from", "date_to", "all", "search", "group", "status", "type", "payment", "level", "job", "kind", "method")
]


class ReportView(APIView):
    access = "reports.view"

    def report(self, key):
        if key not in REPORTS:
            raise Http404
        return REPORTS[key]

    @extend_schema(
        parameters=[*FILTERS, OpenApiParameter("page"), OpenApiParameter("page_size")],
        responses={200: dict},
        summary="One report: summary, chart data and a page of rows",
    )
    def get(self, request, key):
        report = self.report(key)
        filters = read_filters(report, request.query_params)
        result = report.build(filters)
        pages = Pagination()
        rows = pages.paginate_queryset(result.rows, request)
        if result.to_row:
            rows = [result.to_row(r) for r in rows]
        chart = None
        if report.chart:
            form, x, y, kind, title = report.chart
            points = result.chart if result.chart is not None else result.rows
            chart = {"form": form, "title": title, "kind": kind, "rows": [{"label": p[x], "value": p[y]} for p in points]}
        response = pages.get_paginated_response(rows)
        response.data["data"] = {
            "filters": filters,
            "rows": rows,
            "chart": chart,
            "note": result.note,
            "summary": [{"label": label, "value": value, "kind": kind} for label, value, kind in result.summary],
        }
        return response


class ReportExportView(ReportView):
    throttle_scope = "export"
    throttle_reads = True
    TYPES = {"csv": "text/csv; charset=utf-8", "pdf": "application/pdf"}

    @extend_schema(
        parameters=FILTERS,
        responses={(200, "text/csv"): bytes, (200, "application/pdf"): bytes},
        summary="Download a report with all rows that match the filters",
    )
    def get(self, request, key, file_format):
        report = self.report(key)
        if file_format not in self.TYPES:
            raise Http404
        filters = read_filters(report, request.query_params)
        result = report.build(filters)
        limit = EXPORT_LIMIT[file_format]
        rows = list(result.rows[: limit + 1])
        if len(rows) > limit:
            raise DomainError(
                f"This report has more than {limit:,} rows. Choose fewer days or add a filter"
                + (", or export it as CSV." if file_format == "pdf" else "."),
                "too_many_rows",
                422,
            )
        if result.to_row:
            rows = [result.to_row(r) for r in rows]
        if file_format == "csv":
            content = exports.to_csv(report, rows)
        else:
            store = dict(SystemSetting.objects.filter(key__in=("store_name", "currency")).values_list("key", "value"))
            content = exports.to_pdf(
                report,
                rows,
                result.summary,
                result.note,
                _describe(report, filters),
                store["store_name"],
                store["currency"],
                request.user.profile.display_name,
            )
        used = {k: v for k, v in filters.items() if v}
        GeneratedReport.objects.create(
            report_type=key, format=file_format, parameters=used, row_count=len(rows), generated_by_id=request.user.id
        )
        audit(request, "report.export", "generated_reports", {"report": key, "format": file_format, "rows": len(rows)})
        response = HttpResponse(content, content_type=self.TYPES[file_format])
        response["Content-Disposition"] = f'attachment; filename="{key}-{timezone.localdate():%Y-%m-%d}.{file_format}"'
        response["Cache-Control"] = "private, no-store"
        return response


def _describe(report, filters):
    """The filters in words, printed under the title of the PDF."""
    lines = []
    if report.dates:
        start, end = (exports.show(filters[k], "date") for k in ("start", "end"))
        lines.append(
            "All dates"
            if start == end == "–"
            else f"{start} to {end}"
            if "–" not in (start, end)
            else f"From {start}"
            if end == "–"
            else f"Until {end}"
        )
    else:
        lines.append(f"As of {exports.show(timezone.now(), 'datetime')}")
    chosen = [f"{label}: {exports.words(filters[name])}" for name, (label, _, _) in report.choices.items() if filters[name]]
    if filters["search"]:
        chosen.append(f"Search: {filters['search']}")
    return lines + ([", ".join(chosen)] if chosen else [])
