"""Tests of the service around the model: checks, queue, progress, errors, access.

The model itself is replaced by a stand-in here, so these tests say nothing about image quality.
tests/check_model.py runs the real CatVTON model.
"""
import io
import threading
import time

import numpy as np
import pytest
import uvicorn
from catvton_service.config import Config
from catvton_service.engine import CatVTONEngine, TryOnError, check_image, check_output
from catvton_service.jobs import LocalJobs
from catvton_service.relay import relay, wait_until_up
from catvton_service.server import create_app
from fastapi.testclient import TestClient
from PIL import Image

TOKEN = "t" * 32
AUTH = {"Authorization": f"Bearer {TOKEN}"}


def noise(size=(768, 1024)):
    return Image.fromarray(np.random.default_rng(1).integers(0, 255, (size[1], size[0], 3), dtype=np.uint8))


def png(size=(400, 600)):
    buffer = io.BytesIO()
    noise(size).save(buffer, "PNG")
    return buffer.getvalue()


class StandIn:
    ready, version = False, "stand-in"

    def __init__(self):
        self.gate, self.error = threading.Event(), None
        self.gate.set()

    def load(self):
        self.ready = True

    def run(self, person, garment, cloth_type, seed, steps, guidance, report):
        report("generating", 50)
        assert self.gate.wait(5)
        if self.error:
            raise self.error
        return noise()


@pytest.fixture
def service():
    engine, config = StandIn(), Config(token=TOKEN, max_queue=1)
    return engine, TestClient(create_app(LocalJobs(engine, config), config))


def submit(client, **data):
    return client.post("/v1/jobs", headers=AUTH, files={"person": png(), "garment": png()}, data={"cloth_type": "upper", **data})


def wait(client, job_id, *statuses):
    for _ in range(200):
        row = client.get(f"/v1/jobs/{job_id}", headers=AUTH).json()
        if row["status"] in statuses:
            return row
        time.sleep(0.01)
    raise AssertionError(row)


def test_job_runs_and_result_is_served_then_deleted(service):
    _, client = service
    response = submit(client)
    assert response.status_code == 202
    row = wait(client, response.json()["id"], "completed")
    assert (row["progress"], row["width"], row["height"]) == (100, 768, 1024)
    assert "result" not in row
    url = f"/v1/jobs/{row['id']}"
    assert Image.open(io.BytesIO(client.get(url + "/result", headers=AUTH).content)).size == (768, 1024)
    assert client.delete(url, headers=AUTH).status_code == 204
    assert client.get(url, headers=AUTH).status_code == 404


def test_every_job_route_needs_the_token(service):
    _, client = service
    for method, url in [("post", "/v1/jobs"), ("get", "/v1/jobs/x"), ("get", "/v1/jobs/x/result"), ("delete", "/v1/jobs/x")]:
        assert getattr(client, method)(url).status_code == 401
        assert getattr(client, method)(url, headers={"Authorization": "Bearer wrong"}).status_code == 401


def test_service_refuses_to_start_without_a_strong_token():
    with pytest.raises(RuntimeError):
        create_app(None, Config(token="short"))


def test_progress_and_full_queue(service):
    engine, client = service
    engine.gate.clear()
    first = submit(client).json()["id"]
    for _ in range(200):
        if client.get(f"/v1/jobs/{first}", headers=AUTH).json()["stage"] == "generating":
            break
        time.sleep(0.01)
    assert client.get(f"/v1/jobs/{first}/result", headers=AUTH).status_code == 409
    second = submit(client).json()
    assert second["status"] == "queued"
    assert submit(client).status_code == 503
    engine.gate.set()
    wait(client, second["id"], "completed")


@pytest.mark.parametrize("error, code", [(TryOnError("no_person", "No person"), "no_person"), (ValueError("secret detail"), "inference_failed")])
def test_failures_are_reported_without_internals(service, error, code):
    engine, client = service
    engine.error = error
    row = wait(client, submit(client).json()["id"], "failed")
    assert row["error"]["code"] == code
    assert "secret" not in str(row)


def test_bad_requests(service):
    _, client = service
    assert submit(client, cloth_type="hat").status_code == 422
    assert submit(client, steps=1000).status_code == 422
    files = {"person": b"not an image", "garment": png()}
    assert client.post("/v1/jobs", headers=AUTH, files=files, data={"cloth_type": "upper"}).status_code == 422


def test_image_checks():
    with pytest.raises(TryOnError, match="too small"):
        check_image(noise((100, 500)), "person")
    with pytest.raises(TryOnError, match="narrow"):
        check_image(noise((300, 1200)), "person")
    assert check_image(noise((300, 400)).convert("L"), "person").mode == "RGB"
    with pytest.raises(TryOnError, match="empty"):
        check_output(Image.new("RGB", (768, 1024)), (768, 1024))
    with pytest.raises(TryOnError, match="size"):
        check_output(noise((10, 10)), (768, 1024))


@pytest.mark.parametrize("share, ok", [(0.0, False), (0.3, True), (0.99, False)])
def test_mask_coverage_check(share, ok):
    engine = CatVTONEngine(Config(token=TOKEN))
    mask = Image.new("L", (100, 100))
    mask.paste(255, (0, 0, 100, round(100 * share)))
    engine.masker = lambda person, cloth_type: {"mask": mask}
    engine.mask_processor = type("P", (), {"blur": staticmethod(lambda m, blur_factor: m)})
    if ok:
        assert engine.mask(noise(), "upper") is mask
    else:
        with pytest.raises(TryOnError):
            engine.mask(noise(), "upper")


def test_missing_model_code_is_an_error_not_a_fake_image(tmp_path):
    with pytest.raises(ImportError):
        CatVTONEngine(Config(token=TOKEN, code_dir=str(tmp_path), device="cpu")).load()


@pytest.fixture
def local_server():
    """The service on a real port, as it runs inside a Modal GPU container."""
    engine, config = StandIn(), Config(token=TOKEN)
    jobs = LocalJobs(engine, config)
    server = uvicorn.Server(uvicorn.Config(create_app(jobs, config), port=8097, log_level="error"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    wait_until_up("http://127.0.0.1:8097", 10)
    yield engine, jobs
    server.should_exit = True
    thread.join(5)


def run_relay(url="http://127.0.0.1:8097"):
    row, seen = {}, []
    payload = {"person": png(), "garment": png(), "cloth_type": "upper", "seed": 7, "steps": 30, "guidance": 2.5}
    relay(url, TOKEN, payload, lambda **fields: (row.update(fields), seen.append(fields["status"])), every=0.05)
    return row, seen


def test_relay_copies_the_result_and_leaves_nothing_behind(local_server):
    row, seen = run_relay()
    assert row["status"] == "completed" and row["model_version"] == "stand-in" and "id" not in row
    assert Image.open(io.BytesIO(row["result"])).size == (768, 1024)
    assert local_server[1].rows == {}


def test_relay_passes_on_model_errors(local_server):
    local_server[0].error = TryOnError("no_person", "No person was found.")
    row, _ = run_relay()
    assert row["status"] == "failed" and row["error"]["code"] == "no_person" and "result" not in row


def test_relay_reports_a_dead_service():
    row, _ = run_relay("http://127.0.0.1:9")
    assert row["status"] == "failed" and row["error"]["code"] == "inference_failed"
