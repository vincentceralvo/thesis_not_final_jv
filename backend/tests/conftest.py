"""Tests run against a real PostgreSQL database built from supabase/migrations.

A fresh `test_apparel` database is created on the local Supabase server (infra/local/up.sh), with
Supabase's own auth and storage schemas copied in, so triggers, constraints and RLS are the real ones.
"""
import io
import subprocess
import time
import uuid
from pathlib import Path

import jwt
import psycopg
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from django.conf import settings
from django.core.cache import cache
from django.db import connection, connections
from PIL import Image
from rest_framework.test import APIClient

ROOT = Path(__file__).resolve().parents[2]
TEST_DB = "test_apparel"
KEY = ec.generate_private_key(ec.SECP256R1())


def _dsn(name):
    db = settings.DATABASES["default"]
    return f"postgresql://{db['USER']}:{db['PASSWORD']}@{db['HOST']}:{db['PORT']}/{name}"


@pytest.fixture(scope="session")
def django_db_setup(django_db_blocker):
    dump = subprocess.run(
        ["docker", "compose", "-f", str(ROOT / "infra/local/compose.yaml"), "exec", "-T", "db", "pg_dump", "-U", "postgres",
         "--schema-only", "--no-owner", "-n", "auth", "-n", "storage", "postgres"],
        check=True, capture_output=True, text=True).stdout
    # Our own triggers and policies on those schemas come from the migrations instead.
    lines, skip = [], False
    for line in dump.splitlines():
        if line.startswith(("CREATE TRIGGER on_auth_user", "CREATE POLICY")):
            skip = True
        if not skip and not line.startswith(("CREATE SCHEMA", "\\")) and "DEFAULT PRIVILEGES" not in line:
            lines.append(line)
        if skip and line.endswith(";"):
            skip = False
    with psycopg.connect(_dsn("postgres"), autocommit=True) as admin:
        admin.execute(f"drop database if exists {TEST_DB} with (force)")
        admin.execute(f"create database {TEST_DB}")
    with psycopg.connect(_dsn(TEST_DB)) as conn:
        conn.execute("create schema auth; create schema storage")
        conn.execute("\n".join(lines))
        conn.execute("reset all")
        # Supabase's default grants, which the migrations must take away
        conn.execute("grant usage on schema public to anon, authenticated; "
                     "alter default privileges in schema public grant all on tables to anon, authenticated; "
                     "alter default privileges in schema public grant all on sequences to anon, authenticated")
        for path in sorted((ROOT / "supabase/migrations").glob("*.sql")):
            conn.execute(path.read_text())
    settings.DATABASES["default"]["NAME"] = connections["default"].settings_dict["NAME"] = TEST_DB
    with django_db_blocker.unblock():
        connection.close()
    yield
    with django_db_blocker.unblock():
        connections.close_all()


@pytest.fixture(autouse=True)
def _local_signing_key(monkeypatch):
    """Tokens in tests are signed by a test key; the verification code is the real one."""
    from accounts import authentication

    class Keys:
        def get_signing_key_from_jwt(self, token):
            jwt.get_unverified_header(token)
            return type("Key", (), {"key": KEY.public_key()})

    monkeypatch.setattr(authentication, "_jwks", Keys())
    cache.clear()


def make_token(user_id, key=KEY, **claims):
    now = int(time.time())
    body = {"sub": str(user_id), "aud": "authenticated", "iss": settings.SUPABASE_JWT_ISSUER, "iat": now, "exp": now + 600,
            "role": "authenticated"} | claims
    return jwt.encode(body, key, algorithm="ES256")


@pytest.fixture
def make_user(db):
    """Create an account the way Supabase Auth does, by inserting into auth.users."""
    from accounts.models import Profile, Role

    def make(role="customer", email=None, name="Test Person"):
        user_id = uuid.uuid4()
        with connection.cursor() as cursor:
            cursor.execute("insert into auth.users (id, email, raw_user_meta_data) values (%s, %s, jsonb_build_object('full_name', %s::text))",
                           [user_id, email or f"{role}-{user_id.hex[:8]}@example.com", name])
        if role != "customer":
            Profile.objects.filter(pk=user_id).update(role=Role.objects.get(key=role))
        return Profile.objects.select_related("role", "customer").get(pk=user_id)

    return make


@pytest.fixture
def as_user():
    def login(profile):
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {make_token(profile.id)}")
        return client

    return login


@pytest.fixture
def client_for(make_user, as_user):
    return lambda role="customer": as_user(make_user(role))


@pytest.fixture
def anon():
    return APIClient()


@pytest.fixture
def rls(db):
    """Run SQL as a browser would through Supabase's Data API: rls(profile or None, sql, params)."""
    def run(profile, sql, params=None):
        from django.db import transaction
        with transaction.atomic(), connection.cursor() as cursor:
            cursor.execute("select set_config('request.jwt.claims', %s, true)",
                           [f'{{"sub":"{profile.id}","role":"authenticated"}}' if profile else '{"role":"anon"}'])
            cursor.execute(f"set local role {'authenticated' if profile else 'anon'}")
            cursor.execute(sql, params)
            rows = cursor.fetchall() if cursor.description else cursor.rowcount
            cursor.execute("reset role")
            return rows
    return run


def image_file(size=(600, 800), color=(200, 180, 160), fmt="JPEG", name="photo.jpg", **save):
    buffer = io.BytesIO()
    Image.new("RGB", size, color).save(buffer, fmt, **save)
    buffer.seek(0)
    buffer.name = name
    return buffer
