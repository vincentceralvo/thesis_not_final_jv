"""Dashboard and reports: every figure is checked against records the test creates itself."""
import csv
import io
from datetime import datetime, timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from inventory.services import move_stock
from orders.models import Order
from production.models import ProductionJob
from reports.models import GeneratedReport
from transactions.models import Transaction

pytestmark = pytest.mark.django_db
REPORTS = ("sales", "best-sellers", "purchases", "inventory", "low-stock", "order-status", "production", "transactions")


def data(response, code=200):
    assert response.status_code == code, response.json()
    return response.json()["data"]


def summary(result):
    return {s["label"]: s["value"] for s in result["summary"]}


@pytest.fixture
def staff(make_user):
    return make_user("manager", name="Mara Santos")


@pytest.fixture
def client(as_user, staff):
    return as_user(staff)


@pytest.fixture
def trade(shop, make_user, order_for, move, client, staff):
    """Three orders: a completed one (2 shirts, paid 1000, refunded 200), a confirmed gown (paid 500), and a cancelled shirt."""
    ana, ben = make_user(name="Ana Cruz"), make_user(name="Ben Diaz")
    first, gown, dropped = order_for(ana, (shop.white_m, 2)), order_for(ben, (shop.gown_m, 1)), order_for(ben, (shop.black_m, 1))
    move(staff, first["id"], "confirmed")
    move(staff, gown["id"], "confirmed")

    def pay(order, amount, kind="payment", when=None, method="cash"):
        body = {"order_id": order["id"], "transaction_type": kind, "amount": amount, "payment_method": method}
        if when:
            body["paid_at"] = when.isoformat()
        return data(client.post("/api/v1/admin/transactions", body), 201)

    pay(first, "1000")
    move(staff, first["id"], "ready_for_pickup", "completed")
    pay(first, "200", "refund")
    pay(gown, "500", method="e_wallet")
    move(staff, dropped["id"], "cancelled", note="Changed plans")
    assert Order.objects.get(pk=dropped["id"]).status == "cancelled"
    from types import SimpleNamespace
    return SimpleNamespace(ana=ana, ben=ben, first=first, gown=gown, dropped=dropped, pay=pay)


def test_dashboard_matches_the_records(client, trade, shop):
    d = data(client.get("/api/v1/admin/dashboard"))
    assert d["customers"] == {"total": 2, "new": 2}
    assert d["orders"]["total"] == 3
    assert {k: v for k, v in d["orders"]["by_status"].items() if v} == {"confirmed": 1, "completed": 1, "cancelled": 1}
    assert (d["sales"]["payments"], d["sales"]["refunds"], d["sales"]["net"]) == ("1500.00", "200.00", "1300.00")
    assert len(d["sales"]["trend"]) == 30 and d["sales"]["trend"][-1]["net"] == "1300.00"
    assert d["sales"]["trend"][0]["net"] == "0"
    assert [(b["name"], b["units"], b["revenue"]) for b in d["best_sellers"]] == [("Linen Shirt", 2, "1000.00"), ("Evening Gown", 1, "3000.00")]
    # white M 5 - 2, white L 0, black M 3; cost 200 each
    assert d["inventory"] == {"variants": 3, "units": 6, "value": "1200.00", "out": 1, "low": 2, "no_cost": 0}
    assert d["products"]["categories"] == [{"name": "Tops", "count": 2}]
    assert d["production"]["open"] == 1
    assert len(d["orders"]["recent"]) == 3 and len(d["sales"]["recent"]) == 3


def test_dashboard_range_and_comparison(client, trade):
    old = timezone.now() - timedelta(days=40)
    Order.objects.filter(pk=trade.gown["id"]).update(confirmed_at=old, created_at=old)
    trade.pay(trade.gown, "400", when=old)
    d = data(client.get("/api/v1/admin/dashboard"))
    assert d["sales"]["net"] == "1300.00" and d["sales"]["change"] == 225.0  # 400 in the 30 days before
    assert [b["name"] for b in d["best_sellers"]] == ["Linen Shirt"]
    day = timezone.localtime(old).date()
    d = data(client.get(f"/api/v1/admin/dashboard?date_from={day}&date_to={day}"))
    assert d["sales"]["net"] == "400.00" and d["orders"]["placed"] == 1 and d["sales"]["change"] is None
    assert client.get("/api/v1/admin/dashboard?date_from=2026-02-01&date_to=2026-01-01").status_code == 400


def test_dashboard_shows_only_what_the_role_may_see(client_for, trade, make_user, as_user, anon):
    stock = data(client_for("inventory_staff").get("/api/v1/admin/dashboard"))
    assert stock.keys() == {"date_from", "date_to", "products", "inventory"}
    tailor = make_user("production_staff")
    mine = data(as_user(tailor).get("/api/v1/admin/dashboard"))
    assert mine.keys() == {"date_from", "date_to", "production"}
    assert (mine["production"]["mine"], mine["production"]["open"]) == (True, 0)  # nothing assigned yet
    assert client_for().get("/api/v1/admin/dashboard").status_code == 403
    assert anon.get("/api/v1/admin/dashboard").status_code == 401


def test_business_days_follow_the_store_time_zone(client, trade, settings):
    """23:30 and 00:30 in Manila are different days, although both are the same day in UTC."""
    zone = timezone.get_default_timezone()
    late, early = datetime(2026, 3, 1, 23, 30, tzinfo=zone), datetime(2026, 3, 2, 0, 30, tzinfo=zone)
    Order.objects.filter(pk=trade.gown["id"]).update(created_at=late - timedelta(days=2), confirmed_at=late - timedelta(days=1))
    trade.pay(trade.gown, "100", when=late)
    trade.pay(trade.gown, "30", when=early)
    r = data(client.get("/api/v1/admin/reports/sales?date_from=2026-03-01&date_to=2026-03-02"))
    assert [(x["period"], x["net"]) for x in r["rows"]] == [("2026-03-01", "100.00"), ("2026-03-02", "30.00")]


@pytest.mark.parametrize("group, periods", [("day", 59), ("week", 9), ("month", 2), ("year", 1)])
def test_sales_groups_add_up(client, trade, group, periods):
    zone = timezone.get_default_timezone()
    new_year = datetime(2026, 1, 1, tzinfo=zone)
    Order.objects.filter(pk=trade.gown["id"]).update(created_at=new_year, confirmed_at=new_year)
    trade.pay(trade.gown, "100", when=datetime(2026, 1, 5, 9, tzinfo=zone))
    trade.pay(trade.gown, "50", when=datetime(2026, 2, 28, 22, tzinfo=zone))
    response = client.get(f"/api/v1/admin/reports/sales?group={group}&date_from=2026-01-01&date_to=2026-02-28&page_size=100")
    r = data(response)
    assert len(r["rows"]) == periods == response.json()["meta"]["total"]
    assert sum(Decimal(x["net"]) for x in r["rows"]) == Decimal(summary(r)["Recorded sales"]) == 150
    assert len(r["chart"]["rows"]) == periods


def test_corrections_and_voids_change_the_reports(client, trade):
    row = Transaction.objects.get(original_amount=1000)
    client.post(f"/api/v1/admin/transactions/{row.id}/adjust", {"new_amount": "900", "reason": "Typing error"})
    r = data(client.get("/api/v1/admin/reports/transactions"))
    assert summary(r) == {"Net": "1200.00", "Payments": "1400.00", "Refunds": "200.00", "Transactions": 3}
    assert sorted(x["amount"] for x in r["rows"]) == ["-200.00", "500.00", "900.00"]
    assert [x["adjusted"] for x in r["rows"] if x["amount"] == "900.00"] == ["Yes"]
    r = data(client.get("/api/v1/admin/reports/transactions?kind=payment&method=e_wallet"))
    assert [x["amount"] for x in r["rows"]] == ["500.00"]


def test_other_reports(client, trade, shop, staff):
    r = data(client.get("/api/v1/admin/reports/best-sellers"))
    assert [(x["name"], x["units"], x["share"]) for x in r["rows"]] == [("Linen Shirt", 2, 66.7), ("Evening Gown", 1, 33.3)]
    assert summary(r)["Value of items"] == "4000.00"

    r = data(client.get("/api/v1/admin/reports/purchases"))
    assert [(x["customer"], x["items"], x["total"], x["paid"]) for x in r["rows"]] == [
        ("Ana Cruz", "2 × Linen Shirt", "1000.00", "800.00"), ("Ben Diaz", "1 × Evening Gown", "3000.00", "500.00")]
    assert summary(r) == {"Customers": 2, "Orders": 2, "Order value": "4000.00", "Paid": "1300.00"}
    assert len(data(client.get("/api/v1/admin/reports/purchases?search=ana"))["rows"]) == 1

    r = data(client.get("/api/v1/admin/reports/inventory"))
    assert summary(r) == {"Units in stock": 6, "Inventory value": "1200.00", "Variants": 3, "Low": 2, "Out of stock": 1}
    assert len(data(client.get("/api/v1/admin/reports/inventory?level=out_of_stock"))["rows"]) == 1
    move_stock(shop.black_m.id, 10, "stock_in", "Delivery", staff.id)
    r = data(client.get("/api/v1/admin/reports/low-stock"))
    assert [(x["variant"], x["quantity"], x["level"]) for x in r["rows"]] == [("White, L", 0, "out_of_stock"), ("White, M", 3, "low")]

    r = data(client.get("/api/v1/admin/reports/order-status"))
    assert summary(r) == {"Orders": 3, "Open": 1, "Completed": 1, "Cancelled": 1, "Order value": "4000.00"}
    assert len(data(client.get("/api/v1/admin/reports/order-status?status=cancelled&type=ready_made"))["rows"]) == 1

    ProductionJob.objects.update(due_date=timezone.localdate() - timedelta(days=1))
    r = data(client.get("/api/v1/admin/reports/production"))
    assert summary(r) == {"Jobs": 1, "Open": 1, "Finished": 0, "Late": 1}
    assert r["rows"][0]["late"] == "Yes"


@pytest.mark.parametrize("key", REPORTS)
def test_every_report_exports_the_rows_it_shows(client, trade, staff, key):
    shown = client.get(f"/api/v1/admin/reports/{key}?page_size=100")
    file = client.get(f"/api/v1/admin/reports/{key}/export.csv")
    assert file.status_code == 200 and file["content-type"].startswith("text/csv")
    rows = list(csv.reader(io.StringIO(file.content.decode("utf-8-sig"))))
    assert len(rows) - 1 == shown.json()["meta"]["total"] == GeneratedReport.objects.get().row_count
    pdf = client.get(f"/api/v1/admin/reports/{key}/export.pdf")
    assert pdf.content.startswith(b"%PDF") and f'filename="{key}-' in pdf["content-disposition"]
    log = GeneratedReport.objects.get(format="pdf")
    assert (log.report_type, log.generated_by_id) == (key, staff.id)


def test_csv_does_not_run_formulas(client, trade):
    from accounts.models import Profile
    Profile.objects.filter(pk=trade.ana.pk).update(full_name='=HYPERLINK("http://x")')
    text = client.get("/api/v1/admin/reports/purchases/export.csv").content.decode("utf-8-sig")
    assert "\"'=HYPERLINK" in text


def test_long_reports_ask_for_a_filter(client, trade, monkeypatch):
    from reports import views
    monkeypatch.setitem(views.EXPORT_LIMIT, "pdf", 1)
    response = client.get("/api/v1/admin/reports/order-status/export.pdf")
    assert (response.status_code, response.json()["error"]["code"]) == (422, "too_many_rows")


def test_empty_store_has_empty_reports(client):
    for key in REPORTS:
        assert client.get(f"/api/v1/admin/reports/{key}").status_code == 200
        assert client.get(f"/api/v1/admin/reports/{key}/export.pdf").status_code == 200
    assert data(client.get("/api/v1/admin/reports/sales?all=true"))["rows"]
    assert client.get("/api/v1/admin/dashboard").status_code == 200


def test_reports_need_the_permission(client_for, anon, client):
    for path in ("", "/sales", "/sales/export.csv", "/inventory/export.pdf"):
        assert anon.get(f"/api/v1/admin/reports{path}").status_code == 401
        for role in ("customer", "inventory_staff", "production_staff"):
            assert client_for(role).get(f"/api/v1/admin/reports{path}").status_code == 403
    assert client.get("/api/v1/admin/reports/unknown").status_code == 404
    assert client.get("/api/v1/admin/reports/sales/export.docx").status_code == 404
    assert client.get("/api/v1/admin/reports/sales?group=hour").status_code == 400
    assert client.get("/api/v1/admin/reports/sales?date_from=yesterday").status_code == 400
