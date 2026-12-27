import io
import time

import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from django.apps import apps
from django.db import IntegrityError, connection
from PIL import Image
from rest_framework.test import APIClient

from accounts.models import Profile, Role
from common.models import AuditLog

from .conftest import image_file, make_token

pytestmark = pytest.mark.django_db


def test_every_model_matches_the_sql_schema():
    for model in apps.get_models():
        list(model.objects.all()[:1])


def test_health_and_unknown_address(anon):
    assert anon.get("/api/v1/health").json() == {"success": True, "data": {"status": "ok"}}
    assert anon.get("/api/v1/nope").json()["error"]["code"] == "not_found"


# ---------- authentication ----------
def test_signup_creates_customer_and_ignores_requested_role(db):
    with connection.cursor() as cursor:
        cursor.execute("""insert into auth.users (id, email, raw_user_meta_data)
                          values (gen_random_uuid(), 'sly@example.com', '{"full_name":"Sly","role":"administrator"}') returning id""")
        user_id = cursor.fetchone()[0]
    profile = Profile.objects.get(pk=user_id)
    assert (profile.role.key, profile.full_name) == ("customer", "Sly")
    assert profile.customer


@pytest.mark.parametrize("claims", [
    {"exp": int(time.time()) - 60}, {"aud": "anon"}, {"iss": "https://evil.example/auth/v1"},
])
def test_bad_claims_are_refused(make_user, claims):
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {make_token(make_user().id, **claims)}")
    response = client.get("/api/v1/me")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "invalid_token"


def test_token_signed_by_another_key_is_refused(make_user):
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {make_token(make_user().id, key=ec.generate_private_key(ec.SECP256R1()))}")
    assert client.get("/api/v1/me").status_code == 401


def test_no_token_and_garbage_token(anon):
    assert anon.get("/api/v1/me").status_code == 401
    anon.credentials(HTTP_AUTHORIZATION="Bearer not-a-token")
    assert anon.get("/api/v1/me").status_code == 401


def test_deactivated_account_is_refused(make_user, as_user):
    user = make_user()
    Profile.objects.filter(pk=user.pk).update(is_active=False)
    response = as_user(user).get("/api/v1/me")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "account_inactive"


# ---------- profile ----------
def test_update_own_profile(make_user, as_user):
    user = make_user()
    response = as_user(user).patch("/api/v1/me", {"full_name": " Ana Cruz ", "phone": "+63 917 000 0000", "address": "Lipa"})
    assert response.status_code == 200
    assert response.json()["data"]["full_name"] == "Ana Cruz"
    user.refresh_from_db()
    assert user.customer.address == "Lipa"


def test_profile_ignores_protected_fields_and_validates(make_user, as_user):
    user = make_user()
    client = as_user(user)
    client.patch("/api/v1/me", {"full_name": "X", "role": "administrator", "email": "new@example.com", "is_active": False})
    after = Profile.objects.get(pk=user.pk)
    assert (after.role.key, after.email, after.is_active) == ("customer", user.email, True)
    response = client.patch("/api/v1/me", {"phone": "<script>"})
    assert response.status_code == 400
    assert "phone" in response.json()["error"]["details"]


def test_avatar_is_cleaned_private_and_removable(make_user, as_user):
    import httpx
    exif = Image.Exif()
    exif[0x010F] = "SecretCamera"
    client = as_user(make_user())
    response = client.post("/api/v1/me/avatar", {"image": image_file(exif=exif)}, format="multipart")
    assert response.status_code == 200, response.json()
    url = response.json()["data"]["avatar_url"]
    stored = httpx.get(url)
    assert stored.status_code == 200
    assert b"SecretCamera" not in stored.content
    assert max(Image.open(io.BytesIO(stored.content)).size) <= 512
    assert httpx.get(url.split("?")[0].replace("/sign/", "/public/")).status_code >= 400
    assert client.delete("/api/v1/me/avatar").json()["data"]["avatar_url"] is None
    assert httpx.get(url).status_code >= 400


@pytest.mark.parametrize("bad", [io.BytesIO(b"<svg onload=alert(1)>"), image_file(size=(40, 40)), image_file(fmt="GIF", name="a.gif")])
def test_bad_images_are_refused(client_for, bad):
    bad.name = "photo.jpg"
    assert client_for().post("/api/v1/me/avatar", {"image": bad}, format="multipart").status_code == 400


def test_consent_give_repeat_withdraw(client_for):
    client = client_for()
    first = client.post("/api/v1/me/consents", {"purpose": "virtual_tryon"}).json()["data"]
    assert client.post("/api/v1/me/consents", {"purpose": "virtual_tryon"}).json()["data"]["id"] == first["id"]
    assert client.delete("/api/v1/me/consents/virtual_tryon").status_code == 204
    assert client.get("/api/v1/me/consents").json()["data"] == []
    assert client.post("/api/v1/me/consents", {"purpose": "marketing"}).status_code == 400


# ---------- roles ----------
ADMIN_URLS = ["users", "roles", "permissions", "audit-logs", "settings"]


@pytest.mark.parametrize("role", ["customer", "manager", "inventory_staff", "production_staff"])
def test_admin_area_is_closed_to_other_roles(client_for, role):
    client = client_for(role)
    assert [client.get(f"/api/v1/admin/{u}").status_code for u in ADMIN_URLS] == [403] * 5


def test_admin_area_open_to_administrator_only(client_for, anon):
    client = client_for("administrator")
    assert [client.get(f"/api/v1/admin/{u}").status_code for u in ADMIN_URLS] == [200] * 5
    assert [anon.get(f"/api/v1/admin/{u}").status_code for u in ADMIN_URLS] == [401] * 5


def test_role_change_applies_and_is_audited(make_user, as_user):
    admin, target = make_user("administrator"), make_user()
    manager = Role.objects.get(key="manager")
    response = as_user(admin).patch(f"/api/v1/admin/users/{target.id}", {"role_id": str(manager.id)})
    assert response.json()["data"]["role"]["key"] == "manager"
    log = AuditLog.objects.first()
    assert (log.action, log.actor_email, log.details["after"]["role"]) == ("user.update", admin.email, "manager")
    assert "orders.manage" in as_user(target).get("/api/v1/me").json()["data"]["permissions"]


def test_administrators_cannot_lock_the_store_out(make_user, as_user):
    admin = make_user("administrator")
    response = as_user(admin).patch(f"/api/v1/admin/users/{admin.id}", {"is_active": False})
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "self_lockout"


def test_role_permissions_can_change_except_fixed_roles(client_for):
    client = client_for("administrator")
    roles = {r["key"]: r for r in client.get("/api/v1/admin/roles").json()["data"]}
    url = f"/api/v1/admin/roles/{roles['inventory_staff']['id']}"
    response = client.patch(url, {"permissions": ["inventory.view", "reports.view"]})
    assert response.json()["data"]["permissions"] == ["inventory.view", "reports.view"]
    assert client.patch(url, {"permissions": ["made.up"]}).status_code == 400
    for fixed in ("administrator", "customer"):
        assert client.patch(f"/api/v1/admin/roles/{roles[fixed]['id']}", {"permissions": []}).status_code == 409


def test_settings_are_validated(client_for):
    client = client_for("administrator")
    assert client.patch("/api/v1/admin/settings/currency", {"value": "pesos"}).status_code == 400
    assert client.patch("/api/v1/admin/settings/currency", {"value": "USD"}).json()["data"]["value"] == "USD"


def test_audit_log_cannot_be_altered(client_for):
    client_for("administrator").patch("/api/v1/admin/settings/currency", {"value": "USD"})
    with pytest.raises(IntegrityError):
        AuditLog.objects.update(action="nothing.happened")


# ---------- row level security ----------
def test_rls_is_on_everywhere(db):
    with connection.cursor() as cursor:
        cursor.execute("select relname from pg_class where relnamespace='public'::regnamespace and relkind='r' and not relrowsecurity")
        assert cursor.fetchall() == []


def test_rls_people_see_only_themselves(make_user, rls):
    ana, ben = make_user(), make_user()
    assert rls(ana, "select id from profiles") == [(ana.id,)]
    assert rls(ana, "select profile_id from customers") == [(ana.id,)]
    assert rls(ana, "update profiles set full_name='x' where id=%s", [ben.id]) == 0


@pytest.mark.parametrize("sql", [
    "update profiles set role_id = (select role_id from profiles limit 1)",
    "update profiles set is_active = true",
    "insert into audit_logs (action, entity_type) values ('x','y')",
    "insert into orders (customer_id, order_type) values (gen_random_uuid(), 'custom')",
    "select cost_price from products",
    "select unit_cost from order_items",
])
def test_rls_browser_cannot_do_this(make_user, rls, sql):
    from django.db import ProgrammingError
    with pytest.raises(ProgrammingError, match="permission denied"):
        rls(make_user(), sql)


def test_rls_public_sees_no_people(make_user, rls):
    from django.db import ProgrammingError
    make_user()
    with pytest.raises(ProgrammingError, match="permission denied"):
        rls(None, "select * from profiles")


def test_rls_staff_see_only_what_their_role_allows(make_user, rls):
    make_user()
    assert len(rls(make_user("manager"), "select id from customers")) >= 1
    production = make_user("production_staff")
    assert rls(production, "select id from orders") == []
    assert [r[0] for r in rls(production, "select profile_id from customers")] == [production.id]
    assert rls(make_user("manager"), "select * from audit_logs") == []
