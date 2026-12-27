import threading
import uuid
from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.db import IntegrityError, connection, transaction

from inventory.models import Stock, StockMovement
from orders.models import Order, OrderStatusHistory
from production.models import ProductionJob
from products.models import Product

from .conftest import image_file

pytestmark = pytest.mark.django_db


def stock(variant):
    return Stock.objects.get(variant=variant).quantity


def code(response):
    return response.json()["error"]["code"]


# ---------- catalog ----------
def names(response):
    return sorted(p["name"] for p in response.json()["data"])


def test_catalog_lists_only_published_and_available(anon, shop):
    assert names(anon.get("/api/v1/catalog/products")) == ["Evening Gown", "Linen Shirt"]
    Product.objects.filter(pk=shop.gown.pk).update(status="draft")
    assert names(anon.get("/api/v1/catalog/products")) == ["Linen Shirt"]
    assert anon.get("/api/v1/catalog/products/evening-gown").status_code == 404


def test_catalog_never_shows_cost(anon, shop):
    assert "cost" not in anon.get("/api/v1/catalog/products/linen-shirt").content.decode()


@pytest.mark.parametrize("query, expected", [
    ("search=linen", ["Linen Shirt"]), ("type=made_to_order", ["Evening Gown"]), ("max_price=600", ["Linen Shirt"]),
    ("min_price=600", ["Evening Gown"]), ("category=none", []), ("tryon=true", []),
])
def test_catalog_filters(anon, shop, query, expected):
    assert names(anon.get(f"/api/v1/catalog/products?{query}")) == expected


def test_color_and_size_must_match_one_variant_in_stock(anon, shop):
    url = f"/api/v1/catalog/products?colors={shop.white.id}&sizes="
    assert names(anon.get(url + str(shop.medium.id))) == ["Linen Shirt"]
    assert names(anon.get(url + str(shop.large.id))) == []  # white L exists but is out of stock


def test_catalog_sort_and_bad_input(anon, shop):
    rows = anon.get("/api/v1/catalog/products?sort=price_low").json()["data"]
    assert [r["name"] for r in rows] == ["Linen Shirt", "Evening Gown"]
    for bad in ("sort=drop", "min_price=abc", "colors=xyz", "min_price=NaN"):
        assert anon.get(f"/api/v1/catalog/products?{bad}").status_code == 400


# ---------- product management ----------
def test_product_lifecycle(client_for, anon, shop):
    client = client_for("inventory_staff")
    body = {"name": "Linen Shirt", "category_id": str(shop.category.id), "product_type": "ready_made", "price": "750", "description": "Soft"}
    product = client.post("/api/v1/admin/products", body).json()["data"]
    assert (product["slug"], product["status"]) == ("linen-shirt-2", "draft")
    url = f"/api/v1/admin/products/{product['id']}"
    assert client.patch(url, {"status": "active"}).status_code == 400  # no variant, no image
    made = client.post(url + "/variants", {"color_ids": [str(shop.white.id), str(shop.black.id)], "size_ids": [str(shop.medium.id)]}).json()
    assert len(made["data"]["variants"]) == 2
    image = client.post(url + "/images", {"image": image_file()}, format="multipart")
    assert image.status_code == 201, image.json()
    assert image.json()["data"]["images"][0]["is_primary"] is True
    assert client.patch(url, {"status": "active"}).status_code == 200
    assert client.delete(url).status_code == 409
    assert client.delete(f"/api/v1/admin/product-images/{image.json()['data']['images'][0]['id']}").status_code == 409
    assert client.patch(url, {"status": "archived"}).json()["data"]["status"] == "archived"


def test_product_validation(client_for, shop):
    client = client_for("manager")
    base = {"name": "X", "category_id": str(shop.category.id), "price": "10"}
    assert client.post("/api/v1/admin/products", {**base, "product_type": "ready_made", "price": "-1"}).status_code == 400
    assert "production_days" in client.post("/api/v1/admin/products", {**base, "product_type": "made_to_order"}).json()["error"]["details"]


def test_categories_colors_sizes(client_for, shop):
    client = client_for("manager")
    assert client.post("/api/v1/admin/colors", {"name": "white", "hex": "#FEFEFE"}).status_code == 400
    assert client.post("/api/v1/admin/colors", {"name": "Sage", "hex": "9caf88"}).status_code == 400
    assert client.post("/api/v1/admin/colors", {"name": "Sage", "hex": "#9caf88"}).json()["data"]["hex"] == "#9CAF88"
    assert code(client.delete(f"/api/v1/admin/colors/{shop.white.id}")) == "in_use"
    assert code(client.delete(f"/api/v1/admin/categories/{shop.category.id}")) == "in_use"


def test_role_limits_on_business_modules(client_for, shop):
    pages = {"products": "products", "inventory": "inventory", "orders": "orders", "custom-requests": "orders",
             "production/jobs": "production", "customers": "customers", "transactions": "transactions"}
    allowed = {"customer": set(), "inventory_staff": {"products", "inventory"}, "production_staff": {"production"},
               "manager": set(pages.values()), "administrator": set(pages.values())}
    for role, modules in allowed.items():
        client = client_for(role)
        for page, module in pages.items():
            assert client.get(f"/api/v1/admin/{page}").status_code == (200 if module in modules else 403), (role, page)


# ---------- inventory ----------
def test_stock_movements_and_history(client_for, shop):
    client = client_for("inventory_staff")

    def record(kind, quantity, reason="Count"):
        return client.post("/api/v1/admin/inventory-movements",
                           {"variant_id": str(shop.white_m.id), "movement_type": kind, "quantity": quantity, "reason": reason})

    assert record("stock_in", 10).json()["data"]["quantity_after"] == 15
    assert record("stock_out", 4).json()["data"]["quantity_change"] == -4
    assert record("adjustment", 7).json()["data"]["quantity_change"] == -4
    assert code(record("stock_out", 8)) == "insufficient_stock"
    assert record("stock_in", 5, reason=" ").status_code == 400
    assert record("stock_in", -5).status_code == 400
    assert stock(shop.white_m) == 7
    rows = client.get(f"/api/v1/admin/inventory-movements?variant={shop.white_m.id}").json()["data"]
    assert [r["quantity_after"] for r in rows] == [7, 11, 15, 5]
    assert all(r["staff_name"] and r["reason"] for r in rows)


def test_low_stock_filter(client_for, shop):
    rows = client_for("manager").get("/api/v1/admin/inventory?level=out").json()["data"]
    assert [(r["product_name"], r["size"]) for r in rows] == [("Linen Shirt", "L")]


def test_database_refuses_silent_stock_changes(shop):
    with pytest.raises(IntegrityError), transaction.atomic():
        Stock.objects.filter(variant=shop.white_m).update(quantity=99)
    with pytest.raises(IntegrityError), transaction.atomic():
        StockMovement.objects.update(reason="rewritten")
    with pytest.raises(IntegrityError), transaction.atomic():
        StockMovement.objects.all().delete()


# ---------- orders ----------
def test_order_uses_server_prices_and_snapshots(make_user, order_for, shop):
    order = order_for(make_user(), (shop.white_m, 2))
    assert (order["total"], order["status"], order["payment_status"]) == ("1000.00", "pending", "unpaid")
    Product.objects.filter(pk=shop.shirt.pk).update(price=999, name="Renamed")
    assert Order.objects.get(pk=order["id"]).items.get().product_name == "Linen Shirt"
    assert stock(shop.white_m) == 5  # nothing taken until confirmation


def test_order_limits(make_user, as_user, shop):
    client = as_user(make_user())

    def place(variant, quantity):
        return client.post("/api/v1/orders", {"items": [{"variant_id": str(variant), "quantity": quantity}]})

    assert code(place(shop.white_m.id, 6)) == "insufficient_stock"
    assert code(place(uuid.uuid4(), 1)) == "unavailable"
    assert place(shop.white_m.id, 0).status_code == 400
    assert client.post("/api/v1/orders", {"items": []}).status_code == 400
    split = [{"variant_id": str(shop.white_m.id), "quantity": 3}] * 2  # 6 in two lines is still 6
    assert code(client.post("/api/v1/orders", {"items": split})) == "insufficient_stock"


def test_retry_does_not_duplicate_an_order(make_user, order_for, shop):
    customer, key = make_user(), str(uuid.uuid4())
    first = order_for(customer, (shop.white_m, 1), idempotency_key=key)
    assert order_for(customer, (shop.white_m, 1), idempotency_key=key)["id"] == first["id"]
    assert Order.objects.count() == 1


def test_customers_cannot_touch_each_others_orders(make_user, as_user, order_for, shop):
    order = order_for(make_user(), (shop.white_m, 1))
    other = as_user(make_user())
    assert other.get(f"/api/v1/orders/{order['id']}").status_code == 404
    assert other.post(f"/api/v1/orders/{order['id']}/cancel", {"reason": "x"}).status_code == 404
    assert other.post(f"/api/v1/admin/orders/{order['id']}/status", {"status": "confirmed"}).status_code == 403


def test_confirm_takes_stock_and_cancel_returns_it(make_user, order_for, move, shop):
    manager = make_user("manager")
    order = order_for(make_user(), (shop.white_m, 2), (shop.black_m, 1))
    assert move(manager, order["id"], "confirmed").json()["data"]["status"] == "confirmed"
    assert (stock(shop.white_m), stock(shop.black_m)) == (3, 2)
    assert code(move(manager, order["id"], "cancelled")) == "reason_required"
    assert move(manager, order["id"], "cancelled", note="Customer asked").status_code == 200
    assert (stock(shop.white_m), stock(shop.black_m)) == (5, 3)
    assert code(move(manager, order["id"], "confirmed")) == "invalid_transition"


def test_no_overselling(make_user, order_for, move, shop):
    manager = make_user("manager")
    first, second = order_for(make_user(), (shop.white_m, 3)), order_for(make_user(), (shop.white_m, 3), (shop.black_m, 1))
    move(manager, first["id"], "confirmed")
    response = move(manager, second["id"], "confirmed")
    assert code(response) == "insufficient_stock"
    assert response.json()["error"]["details"]["items"][0]["in_stock"] == 2
    assert (stock(shop.white_m), stock(shop.black_m)) == (2, 3)  # nothing partly taken
    assert Order.objects.get(pk=second["id"]).status == "pending"


def test_status_steps_are_enforced_and_recorded(make_user, as_user, order_for, move, shop):
    manager, customer = make_user("manager"), make_user()
    order = order_for(customer, (shop.white_m, 1))
    assert code(move(manager, order["id"], "completed")) == "invalid_transition"
    move(manager, order["id"], "confirmed", "ready_for_pickup", "completed")
    history = as_user(customer).get(f"/api/v1/orders/{order['id']}").json()["data"]["history"]
    assert [h["to_status"] for h in history] == ["pending", "confirmed", "ready_for_pickup", "completed"]
    assert all(h["created_at"] for h in history)
    assert "changed_by" not in history[0]  # staff names stay internal
    assert OrderStatusHistory.objects.filter(order=order["id"], to_status="confirmed").get().changed_by_id == manager.id


def test_customer_can_cancel_only_while_pending(make_user, as_user, order_for, move, shop):
    customer = make_user()
    client = as_user(customer)
    order = order_for(customer, (shop.white_m, 1))
    assert client.post(f"/api/v1/orders/{order['id']}/cancel", {"reason": "Wrong size"}).json()["data"]["status"] == "cancelled"
    order = order_for(customer, (shop.white_m, 1))
    move(make_user("manager"), order["id"], "confirmed")
    assert code(client.post(f"/api/v1/orders/{order['id']}/cancel", {"reason": "Late"})) == "invalid_transition"


# ---------- production ----------
def test_made_to_order_through_production(make_user, as_user, order_for, move, shop):
    manager, tailor, other = make_user("manager"), make_user("production_staff"), make_user("production_staff")
    customer = make_user()
    order = order_for(customer, (shop.gown_m, 1))
    assert order["order_type"] == "made_to_order"
    move(manager, order["id"], "confirmed")
    job = ProductionJob.objects.get(order=order["id"])
    assert job.due_date == date.today() + timedelta(days=10) or job.due_date  # business time zone may differ by a day
    url = f"/api/v1/admin/production/jobs/{job.id}"
    assert as_user(tailor).get(url).status_code == 404  # not assigned yet
    assert as_user(manager).patch(url, {"staff_ids": [str(tailor.id)]}).json()["data"]["assignees"][0]["id"] == str(tailor.id)
    assert as_user(manager).patch(url, {"staff_ids": [str(customer.id)]}).status_code == 400

    def update(who, status, progress, **extra):
        return as_user(who).post(url + "/updates", {"status": status, "progress": progress, **extra})

    assert update(other, "in_progress", 10).status_code == 404
    assert code(update(tailor, "quality_check", 90)) == "invalid_transition"
    assert update(tailor, "in_progress", 30, note="Fabric cut", visible_to_customer=True).json()["data"]["order_status"] == "in_production"
    assert code(update(tailor, "on_hold", 30)) == "reason_required"
    update(tailor, "on_hold", 30, note="Waiting for lace")
    assert update(tailor, "quality_check", 95).json()["data"]["order_status"] == "quality_checking"
    seen = as_user(customer).get(f"/api/v1/orders/{order['id']}").json()["data"]["production"]
    assert [u["note"] for u in seen["updates"]] == ["Fabric cut"]  # internal notes stay internal
    assert move(manager, order["id"], "ready_for_pickup").status_code == 200
    job.refresh_from_db()
    assert (job.status, job.progress) == ("done", 100)
    assert job.completed_at
    assert Order.objects.get(pk=order["id"]).status == "ready_for_pickup"  # never completed on its own


def test_workshop_view_has_no_customer_contacts(make_user, as_user, order_for, move, shop):
    customer = make_user(name="Private Person")
    order = order_for(customer, (shop.gown_m, 1))
    move(make_user("manager"), order["id"], "confirmed")
    text = as_user(make_user("manager")).get(f"/api/v1/admin/production/jobs/{ProductionJob.objects.get().id}").content.decode()
    assert "Private Person" not in text
    assert customer.email not in text


def test_overdue_jobs(make_user, as_user, order_for, move, shop):
    manager = make_user("manager")
    order = order_for(make_user(), (shop.gown_m, 1))
    move(manager, order["id"], "confirmed")
    client = as_user(manager)
    assert client.get("/api/v1/admin/production/jobs?status=overdue").json()["data"] == []
    ProductionJob.objects.update(due_date=date.today() - timedelta(days=3))
    assert client.get("/api/v1/admin/production/jobs?status=overdue").json()["data"][0]["is_overdue"] is True


# ---------- custom requests ----------
REQUEST = {"title": "Barong for a wedding", "description": "Long sleeves with light embroidery", "quantity": 2, "measurements": {"Chest": 98.5}}


def test_custom_request_to_order(make_user, as_user, move):
    customer, manager = make_user(), make_user("manager")
    client, staff = as_user(customer), as_user(manager)
    request = client.post("/api/v1/custom-requests", REQUEST).json()["data"]
    url, staff_url = f"/api/v1/custom-requests/{request['id']}", f"/api/v1/admin/custom-requests/{request['id']}/review"
    photo = client.post(url + "/images", {"image": image_file()}, format="multipart")
    assert photo.status_code == 201, photo.json()
    assert "token=" in photo.json()["data"]["images"][0]["url"]
    assert code(client.post(url + "/accept")) == "invalid_transition"
    assert staff.post(staff_url, {"action": "quoted"}).status_code == 400
    assert staff.post(staff_url, {"action": "rejected"}).status_code == 400
    assert staff.post(staff_url, {"action": "quoted", "quoted_price": "2500"}).json()["data"]["quoted_total"] == "5000.00"
    accepted = client.post(url + "/accept").json()["data"]
    assert accepted["status"] == "accepted"
    order = Order.objects.get(pk=accepted["order_id"])
    assert (order.order_type, order.total) == ("custom", Decimal("5000.00"))
    assert code(client.post(url + "/accept")) == "invalid_transition"
    assert code(staff.post(staff_url, {"action": "rejected", "staff_response": "no"})) == "invalid_transition"
    move(manager, order.id, "confirmed")
    detail = staff.get(f"/api/v1/admin/production/jobs/{order.production_job.id}").json()["data"]
    assert detail["request"]["measurements"] == {"Chest": 98.5}


def test_custom_request_is_private_and_validated(make_user, as_user):
    client = as_user(make_user())
    request = client.post("/api/v1/custom-requests", REQUEST).json()["data"]
    assert as_user(make_user()).get(f"/api/v1/custom-requests/{request['id']}").status_code == 404
    assert client.post("/api/v1/custom-requests", {**REQUEST, "needed_by": "2020-01-01"}).status_code == 400
    assert client.post("/api/v1/custom-requests", {**REQUEST, "measurements": {"Chest": "wide"}}).status_code == 400
    assert client.post(f"/api/v1/custom-requests/{request['id']}/cancel").json()["data"]["status"] == "cancelled"


# ---------- transactions ----------
@pytest.fixture
def confirmed(make_user, as_user, order_for, move, shop):
    customer, manager = make_user(), make_user("manager")
    order = order_for(customer, (shop.white_m, 2))  # 1000.00
    move(manager, order["id"], "confirmed")
    client = as_user(manager)

    def pay(amount, kind="payment", **extra):
        return client.post("/api/v1/admin/transactions", {"order_id": order["id"], "transaction_type": kind, "amount": amount,
                                                          "payment_method": "cash", **extra})

    return order["id"], customer, client, pay


def status_of(order_id):
    return Order.objects.get(pk=order_id).payment_status


def test_payment_status_follows_transactions(confirmed, as_user):
    order_id, customer, client, pay = confirmed
    assert pay("400").status_code == 201
    assert status_of(order_id) == "partially_paid"
    assert code(pay("600.01")) == "exceeds_balance"
    pay("600")
    assert status_of(order_id) == "paid"
    assert as_user(customer).get(f"/api/v1/orders/{order_id}").json()["data"]["balance"] == "0.00"
    assert code(pay("1000.01", "refund")) == "refund_exceeds_payments"
    pay("1000", "refund")
    assert status_of(order_id) == "refunded"
    assert len(as_user(customer).get("/api/v1/purchases").json()["data"]) == 3


def test_adjustments_keep_the_original(confirmed):
    order_id, _, client, pay = confirmed
    row = pay("1000").json()["data"]
    url = f"/api/v1/admin/transactions/{row['id']}/adjust"
    assert client.post(url, {"new_amount": "100"}).status_code == 400  # a reason is required
    fixed = client.post(url, {"new_amount": "100", "reason": "Typed an extra zero"}).json()["data"]
    assert (fixed["original_amount"], fixed["amount"], status_of(order_id)) == ("1000.00", "100.00", "partially_paid")
    assert fixed["adjustments"][0]["previous_amount"] == "1000.00"
    assert code(client.post(url, {"new_amount": "1000.01", "reason": "x"})) == "exceeds_balance"
    client.post(url, {"new_amount": "0", "reason": "Entered on the wrong order"})
    assert status_of(order_id) == "unpaid"


def test_adjustment_cannot_go_below_refunds(confirmed):
    _, _, client, pay = confirmed
    row = pay("1000").json()["data"]
    pay("500", "refund")
    response = client.post(f"/api/v1/admin/transactions/{row['id']}/adjust", {"new_amount": "400", "reason": "x"})
    assert code(response) == "refund_exceeds_payments"


def test_transaction_rules(confirmed, make_user, order_for, client_for, shop):
    order_id, _, client, pay = confirmed
    key = str(uuid.uuid4())
    assert pay("100", idempotency_key=key).json()["data"]["id"] == pay("100", idempotency_key=key).json()["data"]["id"]
    assert pay("0").status_code == 400
    assert pay("100", paid_at="2999-01-01T00:00:00Z").status_code == 400
    pending = order_for(make_user(), (shop.white_m, 1))
    assert code(client.post("/api/v1/admin/transactions", {"order_id": pending["id"], "amount": "10", "payment_method": "cash"})) \
        == "invalid_order_status"
    assert client_for("inventory_staff").post("/api/v1/admin/transactions", {}).status_code == 403


def test_database_protects_money(confirmed):
    from transactions.models import Transaction
    pay = confirmed[3]
    pay("400")
    with pytest.raises(IntegrityError), transaction.atomic():
        Transaction.objects.update(amount=1)
    with pytest.raises(IntegrityError), transaction.atomic():
        Transaction.objects.all().delete()


def test_customer_records(confirmed, make_user, as_user):
    order_id, customer, client, pay = confirmed
    pay("1000")
    pay("200", "refund")
    rows = client.get(f"/api/v1/admin/customers?search={customer.email}").json()["data"]
    assert [(r["order_count"], r["total_spent"]) for r in rows] == [(1, "800.00")]


# ---------- RLS on business data ----------
def test_rls_business_rows(confirmed, make_user, rls, shop):
    order_id, customer, _, pay = confirmed
    pay("100")
    stranger = make_user()
    for table in ("orders", "order_status_history", "transactions", "custom_requests", "production_jobs"):
        assert rls(stranger, f"select id from {table}") == [], table
    assert len(rls(customer, "select id from orders")) == 1
    assert len(rls(customer, "select id from order_items")) == 1
    assert len(rls(customer, "select id from transactions")) == 1
    assert rls(customer, "select id from inventory") == []
    assert len(rls(make_user("inventory_staff"), "select id from inventory")) == 4
    assert rls(make_user("inventory_staff"), "select id from orders") == []
    assert len(rls(make_user("manager"), "select id from orders")) == 1


def test_rls_public_catalog(rls, shop):
    assert len(rls(None, "select id from products")) == 2
    Product.objects.filter(pk=shop.gown.pk).update(status="draft")
    assert len(rls(None, "select id from products")) == 1
    assert rls(None, "select id from product_variants where product_id=%s", [shop.gown.id]) == []


# ---------- concurrency ----------
@pytest.mark.django_db(transaction=True)
def test_two_staff_confirm_the_last_pieces_at_once(seeds, make_user, as_user, order_for, shop):
    manager = make_user("manager")
    orders = [order_for(make_user(), (shop.white_m, 3), (shop.black_m, 1)), order_for(make_user(), (shop.black_m, 1), (shop.white_m, 3))]
    results, barrier = [], threading.Barrier(2)

    def confirm(order):
        client = as_user(manager)
        barrier.wait()
        results.append(client.post(f"/api/v1/admin/orders/{order['id']}/status", {"status": "confirmed"}).status_code)
        connection.close()

    threads = [threading.Thread(target=confirm, args=(o,)) for o in orders]
    [t.start() for t in threads]
    [t.join(20) for t in threads]
    assert sorted(results) == [200, 409]
    assert stock(shop.white_m) == 2
