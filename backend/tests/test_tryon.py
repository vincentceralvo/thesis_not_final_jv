"""Virtual try-on: consent, limits, privacy, failures and clean-up.

The CatVTON service is replaced by a small stand-in that speaks its HTTP API. Its images are plain colors, used only here.
"""
import io
import re
from datetime import timedelta
from pathlib import Path

import httpx
import pytest
from django.core.management import call_command
from django.utils import timezone
from PIL import Image

from common import storage
from common.api import DomainError
from products.models import ProductImage
from virtual_tryon import inference
from virtual_tryon.models import TryOnSession, TryOnUsage

from .conftest import image_file

PERSON = Path(__file__).parent / "fixtures/person.jpg"
URL = "/api/v1/tryon"


class StandInService:
    def __init__(self):
        self.jobs, self.requests, self.down = {}, [], False

    def __call__(self, request):
        self.requests.append(request)
        if self.down:
            raise httpx.ConnectError("down")
        assert request.headers["authorization"] == "Bearer secret-token"
        if request.method == "POST":
            job = {"id": f"job{len(self.jobs)}", "status": "queued", "stage": "queued", "progress": 0}
            self.jobs[job["id"]] = job
            return httpx.Response(202, json=job)
        found = re.fullmatch(r"/v1/jobs/(\w+)(/result)?", request.url.path)
        job = self.jobs.get(found[1])
        if not job:
            return httpx.Response(404)
        if request.method == "DELETE":
            del self.jobs[found[1]]
            return httpx.Response(204)
        if found[2]:
            buffer = io.BytesIO()
            Image.new("RGB", (768, 1024), "teal").save(buffer, "PNG")
            return httpx.Response(200, content=buffer.getvalue())
        return httpx.Response(200, json=job)

    def last(self, **fields):
        list(self.jobs.values())[-1].update(fields)

    def finish(self):
        self.last(status="completed", stage="completed", progress=100, model_version="stand-in", inference_ms=1234)


@pytest.fixture
def service(settings, monkeypatch):
    settings.TRYON_API_URL, settings.TRYON_API_TOKEN, settings.TRYON_BACKGROUND = "http://gpu.test", "secret-token", False
    stand_in = StandInService()
    monkeypatch.setattr(inference, "_client", httpx.Client(transport=httpx.MockTransport(stand_in)))
    return stand_in


@pytest.fixture
def garment(shop):
    path = f"{shop.shirt.id}/garment.jpg"
    try:
        storage.upload(storage.PRODUCT_IMAGES, path, image_file().read())
    except DomainError:
        pass
    yield ProductImage.objects.create(product=shop.shirt, storage_path=path, width=600, height=800, is_garment=True, color=shop.white)
    storage.delete(storage.PRODUCT_IMAGES, [path])


@pytest.fixture
def person(make_user, as_user):
    profile = make_user()
    client = as_user(profile)
    client.profile = profile
    client.post("/api/v1/me/consents", {"purpose": "virtual_tryon"})
    yield client
    client.delete(URL)


def start(client, garment, photo=None, **extra):
    photo = photo or open(PERSON, "rb")
    return client.post(URL, {"product_id": str(garment.product_id), "photo": photo, **extra}, format="multipart")


def data(response, code=200):
    assert response.status_code == code, response.json()
    return response.json()["data"]


def exists(bucket, path):
    try:
        return bool(storage.download(bucket, path))
    except DomainError:
        return False


def test_full_try_on(service, garment, person):
    row = data(start(person, garment), 202)
    assert (row["status"], row["result_url"]) == ("queued", None)
    sent = service.requests[0].content
    assert b'name="cloth_type"\r\n\r\nupper' in sent and sent.count(b"image/jpeg") == 2

    service.last(status="processing", stage="generating", progress=60)
    row = data(person.get(f"{URL}/{row['id']}"))
    assert (row["status"], row["stage"], row["progress"]) == ("processing", "generating", 60)

    service.finish()
    row = data(person.get(f"{URL}/{row['id']}"))
    assert (row["status"], row["progress"], row["inference_ms"]) == ("completed", 100, 1234)
    assert Image.open(io.BytesIO(httpx.get(row["result_url"]).content)).size == (768, 1024)
    assert httpx.get(row["person_url"]).status_code == 200
    assert service.jobs == {}  # nothing stays on the GPU service

    saved = data(person.post(f"{URL}/{row['id']}/save", {"is_saved": True}))
    assert saved["is_saved"] is True
    download = person.get(f"{URL}/{row['id']}/download")
    assert download["content-type"] == "image/jpeg" and "attachment" in download["content-disposition"]
    assert [r["id"] for r in data(person.get(URL))] == [row["id"]]


def test_consent_comes_first(service, garment, client_for):
    response = start(client_for(), garment)
    assert (response.status_code, response.json()["error"]["code"]) == (403, "consent_required")
    assert service.requests == []


def test_withdrawn_consent_stops_new_try_ons(service, garment, person):
    person.delete("/api/v1/me/consents/virtual_tryon")
    assert start(person, garment).status_code == 403


def test_without_a_service_the_feature_says_so(settings, garment, person):
    settings.TRYON_API_URL = ""
    assert data(person.get(f"{URL}/status"))["available"] is False
    response = start(person, garment)
    assert (response.status_code, response.json()["error"]["code"]) == (503, "service_unavailable")
    assert not TryOnSession.objects.exists()


@pytest.mark.parametrize("photo, words", [
    (lambda: image_file((800, 500)), "upright"), (lambda: image_file((600, 800), (5, 5, 5)), "dark"),
    (lambda: image_file((600, 800)), "made out"), (lambda: image_file((200, 300)), "small"), (lambda: io.BytesIO(b"no image"), "readable")])
def test_unsuitable_photos_are_explained(service, garment, person, photo, words):
    file = photo()
    file.name = "photo.jpg"
    response = start(person, garment, file)
    assert response.status_code == 400
    assert words in response.json()["error"]["message"]


def test_product_must_support_try_on(service, shop, person):
    response = person.post(URL, {"product_id": str(shop.gown.id), "photo": open(PERSON, "rb")}, format="multipart")
    assert response.json()["error"]["code"] == "tryon_not_supported"


def test_one_at_a_time_and_daily_limit(service, garment, person):
    from common.models import SystemSetting
    SystemSetting.objects.filter(key="tryon_daily_limit").update(value=2)
    first = data(start(person, garment), 202)
    assert start(person, garment).json()["error"]["code"] == "already_running"
    service.finish()
    person.get(f"{URL}/{first['id']}")
    again = data(person.post(URL, {"product_id": str(garment.product_id), "previous_id": first["id"]}, format="multipart"), 202)
    service.finish()
    person.get(f"{URL}/{again['id']}")
    person.delete(URL)  # deleting does not give generations back
    response = start(person, garment)
    assert (response.status_code, response.json()["error"]["code"]) == (429, "daily_limit")


def test_failures_can_be_retried_and_ours_are_free(service, garment, person):
    service.down = True
    row = data(start(person, garment), 202)
    assert (row["status"], row["error"]["code"]) == ("failed", "service_unavailable")
    assert TryOnUsage.objects.get().count == 0

    service.down = False
    row = data(person.post(f"{URL}/{row['id']}/retry"), 202)
    assert (row["status"], row["error"]) == ("queued", None)
    service.last(status="failed", stage="failed", error={"code": "no_person", "message": "No person was found."})
    row = data(person.get(f"{URL}/{row['id']}"))
    assert row["error"] == {"code": "no_person", "message": "No person was found."}
    assert TryOnUsage.objects.get().count == 1
    assert row["result_url"] is None


def test_short_outage_is_waited_out_but_not_forever(service, garment, person, settings):
    row = data(start(person, garment), 202)
    service.down = True
    assert data(person.get(f"{URL}/{row['id']}"))["status"] == "queued"
    TryOnSession.objects.update(started_at=timezone.now() - timedelta(seconds=settings.TRYON_TIMEOUT_SECONDS + 1))
    assert data(person.get(f"{URL}/{row['id']}"))["error"]["code"] == "timeout"


def test_lost_job_is_reported(service, garment, person):
    row = data(start(person, garment), 202)
    service.jobs.clear()
    assert data(person.get(f"{URL}/{row['id']}"))["error"]["code"] == "job_lost"


def test_a_locked_session_is_left_to_its_owner(service, garment, person):
    row = data(start(person, garment), 202)
    service.finish()
    TryOnSession.objects.update(locked_until=timezone.now() + timedelta(seconds=30))
    assert data(person.get(f"{URL}/{row['id']}"))["status"] == "queued"
    TryOnSession.objects.update(locked_until=timezone.now() - timedelta(seconds=1))
    assert data(person.get(f"{URL}/{row['id']}"))["status"] == "completed"


def test_nobody_else_can_reach_a_try_on(service, garment, person, client_for, make_user, as_user, anon, rls):
    row = data(start(person, garment), 202)
    service.finish()
    person.get(f"{URL}/{row['id']}")
    other = make_user()
    stranger = as_user(other)
    stranger.post("/api/v1/me/consents", {"purpose": "virtual_tryon"})
    one = f"{URL}/{row['id']}"
    for call in (lambda c: c.get(one), lambda c: c.delete(one), lambda c: c.post(f"{one}/retry"), lambda c: c.get(f"{one}/download"),
                 lambda c: c.post(f"{one}/save", {"is_saved": True}),
                 lambda c: c.post(URL, {"product_id": str(garment.product_id), "previous_id": row["id"]}, format="multipart")):
        assert call(stranger).status_code == 404
        assert call(client_for("administrator")).status_code == 403
        assert call(anon).status_code == 401
    assert data(stranger.get(URL)) == []
    for table in ("tryon_sessions", "tryon_images", "tryon_results"):
        assert rls(person.profile, f"select count(*) from {table}")[0][0] > 0
        assert rls(other, f"select count(*) from {table}") == [(0,)]
        assert rls(make_user("administrator"), f"select count(*) from {table}") == [(0,)]
    path = TryOnSession.objects.get().result.storage_path
    assert httpx.get(f"{storage.settings.SUPABASE_URL}/storage/v1/object/public/{storage.TRYON_RESULTS}/{path}").status_code >= 400


def test_deleting_removes_the_files(service, garment, person):
    row = data(start(person, garment), 202)
    service.finish()
    person.get(f"{URL}/{row['id']}")
    session = TryOnSession.objects.get()
    photo, result = session.images.get(kind="person").storage_path, session.result.storage_path
    assert exists(storage.CUSTOMER_UPLOADS, photo) and exists(storage.TRYON_RESULTS, result)
    assert person.delete(f"{URL}/{row['id']}").status_code == 204
    assert not exists(storage.CUSTOMER_UPLOADS, photo) and not exists(storage.TRYON_RESULTS, result)
    assert exists(storage.PRODUCT_IMAGES, garment.storage_path)
    assert not TryOnSession.objects.exists()


def test_deleting_a_running_try_on_cancels_the_job(service, garment, person):
    row = data(start(person, garment), 202)
    person.delete(f"{URL}/{row['id']}")
    assert service.jobs == {}


def test_expired_photos_are_deleted_and_saved_ones_kept(service, garment, person):
    kept = data(start(person, garment), 202)["id"]
    service.finish()
    person.get(f"{URL}/{kept}")
    person.post(f"{URL}/{kept}/save", {"is_saved": True})
    start(person, garment)
    service.finish()
    call_command("sync_tryons")
    assert TryOnSession.objects.filter(status="completed").count() == 2
    TryOnSession.objects.update(expires_at=timezone.now() - timedelta(days=1))
    call_command("sync_tryons")
    assert [str(s.id) for s in TryOnSession.objects.all()] == [kept]
