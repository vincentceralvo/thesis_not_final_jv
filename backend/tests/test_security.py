"""Checks that cover the whole API at once, so a new endpoint can't be forgotten."""
import re
import uuid

import httpx
import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import get_resolver

from common import storage

from .conftest import image_file

pytestmark = pytest.mark.django_db
PUBLIC = {"health", "store", "catalog/products", "catalog/products/x", "catalog/filters"}


def routes(resolver=None, prefix=""):
    """Every address of the API with sample values, and the methods it answers."""
    for entry in (resolver or get_resolver()).url_patterns:
        path = prefix + str(entry.pattern)
        if hasattr(entry, "url_patterns"):
            yield from routes(entry, path)
        elif path.startswith("api/v1/"):
            path = re.sub(r"<uuid:\w+>|\(\?P<pk>[^)]*\)", str(uuid.uuid4()), path)
            path = re.sub(r"\(\?P<\w+>[^)]*\)|<(\w+:)?\w+>", "x", path)
            path = re.sub(r"[\^$]|\\Z|\\", "", path)
            view = entry.callback
            methods = list(getattr(view, "actions", None) or [m for m in ("get", "post", "put", "patch", "delete") if hasattr(view.cls, m)])
            yield path, methods


ROUTES = sorted({(path, method) for path, methods in routes() for method in methods})


def test_the_sweep_finds_the_api():
    assert len(ROUTES) > 80


@pytest.mark.parametrize("path, method", ROUTES)
def test_visitors_reach_only_the_public_addresses(anon, path, method):
    response = getattr(anon, method)(f"/{path}")
    if path.removeprefix("api/v1/") in PUBLIC and method == "get":
        assert response.status_code in (200, 404)
    else:
        assert response.status_code == 401, response.content


def test_customers_reach_no_admin_address(client_for):
    client = client_for()
    for path, method in ROUTES:
        if path.startswith("api/v1/admin/"):
            assert getattr(client, method)(f"/{path}").status_code == 403, path


def test_staff_cannot_use_the_photo_features(client_for):
    client = client_for("administrator")
    for path, method in ROUTES:
        if re.match(r"api/v1/(tryon|skin-tone|palettes)", path):
            assert getattr(client, method)(f"/{path}").status_code == 403, path


@pytest.mark.parametrize("bucket", [storage.CUSTOMER_UPLOADS, storage.TRYON_RESULTS, storage.CUSTOM_REFERENCES, storage.PROFILE_IMAGES])
def test_private_photos_need_a_signed_link(bucket):
    path = storage.upload(bucket, f"{uuid.uuid4()}/{uuid.uuid4()}.jpg", image_file().read())
    base = f"{storage.settings.SUPABASE_URL}/storage/v1/object"
    try:
        for address in (f"{base}/public/{bucket}/{path}", f"{base}/{bucket}/{path}", f"{base}/authenticated/{bucket}/{path}"):
            assert httpx.get(address).status_code >= 400
        link = storage.signed_url(bucket, path, seconds=60)
        assert httpx.get(link).status_code == 200
        assert httpx.get(link[:-3] + "abc").status_code >= 400
    finally:
        storage.delete(bucket, [path])


@pytest.mark.parametrize("address", ["/api/v1/catalog/products", "/api/v1/admin/orders", "/api/v1/admin/products", "/api/v1/admin/transactions",
                                     "/api/v1/admin/customers", "/api/v1/admin/reports/purchases", "/api/v1/admin/dashboard"])
def test_query_count_does_not_grow_with_the_rows(client_for, make_user, order_for, move, shop, address):
    client, staff = client_for("administrator"), make_user("manager")

    def add_order():
        order = order_for(make_user(), (shop.gown_m, 1))
        move(staff, order["id"], "confirmed")
        payment = {"order_id": order["id"], "transaction_type": "payment", "amount": "10", "payment_method": "cash"}
        assert client.post("/api/v1/admin/transactions", payment).status_code == 201

    def queries():
        with CaptureQueriesContext(connection) as seen:
            assert client.get(address).status_code == 200
        return len(seen)

    add_order()
    before = queries()
    for _ in range(4):
        add_order()
    assert queries() <= before


def test_errors_do_not_show_internals(client_for, monkeypatch):
    from orders import views
    monkeypatch.setattr(views.OrderViewSet, "get_queryset", lambda self: 1 / 0)
    response = client_for().get("/api/v1/orders")
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "server_error"
    assert "division" not in response.content.decode()
