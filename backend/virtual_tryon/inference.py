"""Client for the CatVTON GPU service (inference/). The only place that knows its address and token."""
import logging

import httpx
from django.conf import settings

logger = logging.getLogger(__name__)
_client = httpx.Client(timeout=httpx.Timeout(60, connect=10))


class InferenceError(Exception):
    """The service could not be reached, or refused the request."""


class JobNotFound(InferenceError):
    pass


def configured():
    return bool(settings.TRYON_API_URL and settings.TRYON_API_TOKEN)


def _call(method, path, **kwargs):
    if not configured():
        raise InferenceError("No try-on service is configured")
    try:
        response = _client.request(method, f"{settings.TRYON_API_URL}{path}", headers={"Authorization": f"Bearer {settings.TRYON_API_TOKEN}"},
                                   **kwargs)
    except httpx.HTTPError as exc:
        raise InferenceError(type(exc).__name__) from exc
    if response.status_code == 404:
        raise JobNotFound(path)
    if response.is_error:
        logger.error("Try-on service answered %s to %s %s", response.status_code, method, path)
        raise InferenceError(f"HTTP {response.status_code}")
    return response


def submit(person, garment, cloth_type, seed):
    files = {"person": ("person.jpg", person, "image/jpeg"), "garment": ("garment.jpg", garment, "image/jpeg")}
    data = {"cloth_type": cloth_type, "seed": str(seed), "steps": str(settings.TRYON_STEPS), "guidance": str(settings.TRYON_GUIDANCE)}
    return _call("POST", "/v1/jobs", files=files, data=data).json()["id"]


def status(job_id):
    return _call("GET", f"/v1/jobs/{job_id}").json()


def result(job_id):
    return _call("GET", f"/v1/jobs/{job_id}/result").content


def delete(job_id):
    """Best effort. The service also deletes everything after an hour."""
    if job_id:
        try:
            _call("DELETE", f"/v1/jobs/{job_id}")
        except InferenceError as exc:
            logger.warning("Could not delete try-on job: %s", exc)
