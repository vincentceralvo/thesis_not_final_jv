"""Hand a job to a CatVTON service on this machine and copy its progress somewhere else. Used by modal_app.py."""
import logging
import time

import httpx

logger = logging.getLogger(__name__)
FAILED = {"status": "failed", "stage": "failed", "error": {"code": "inference_failed", "message": "The image could not be generated."}}


def wait_until_up(url, seconds=60):
    for _ in range(seconds * 2):
        try:
            if httpx.get(f"{url}/health", timeout=2).is_success:
                return
        except httpx.TransportError:
            pass
        time.sleep(0.5)
    raise RuntimeError("The CatVTON service did not start")


def relay(url, token, payload, update, every=1.0):
    fields = {k: v for k, v in payload.items() if k not in ("person", "garment")}
    files = {k: (k, payload[k]) for k in ("person", "garment")}
    try:
        with httpx.Client(base_url=url, headers={"Authorization": f"Bearer {token}"}, timeout=30) as client:
            job = client.post("/v1/jobs", data=fields, files=files).raise_for_status().json()
            path = f"/v1/jobs/{job['id']}"
            while job["status"] in ("queued", "processing"):
                time.sleep(every)
                job = client.get(path).raise_for_status().json()
                if job["status"] == "processing":
                    update(**{k: v for k, v in job.items() if k != "id"})
            result = {"result": client.get(f"{path}/result").raise_for_status().content} if job["status"] == "completed" else {}
            update(**{k: v for k, v in job.items() if k != "id"}, **result)
            client.delete(path)
    except httpx.HTTPError:
        logger.exception("The local CatVTON service failed")  # details stay in this service's log
        update(**FAILED)
