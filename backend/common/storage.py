"""Supabase Storage client. Uses the secret key, so it only ever runs on the server."""
import logging

import httpx
from django.conf import settings

from .api import DomainError

logger = logging.getLogger(__name__)

PRODUCT_IMAGES = "product-images"
CUSTOMER_UPLOADS = "customer-uploads"
TRYON_RESULTS = "virtual-tryon-results"
CUSTOM_REFERENCES = "custom-request-references"
PROFILE_IMAGES = "profile-images"

_client = httpx.Client(timeout=30)


def _call(method, path, **kwargs):
    headers = {"apikey": settings.SUPABASE_SECRET_KEY, "Authorization": f"Bearer {settings.SUPABASE_SECRET_KEY}"}
    headers.update(kwargs.pop("headers", {}))
    try:
        response = _client.request(method, f"{settings.SUPABASE_URL}/storage/v1/{path}", headers=headers, **kwargs)
        response.raise_for_status()
    except httpx.HTTPError as exc:
        body = exc.response.text[:300] if isinstance(exc, httpx.HTTPStatusError) else ""
        logger.error("Storage %s failed: %s %s", method, type(exc).__name__, body)
        raise DomainError("Image storage is not responding. Please try again.", "storage_unavailable", 503) from exc
    return response


def upload(bucket, path, content, content_type="image/jpeg"):
    _call("POST", f"object/{bucket}/{path}", content=content,
          headers={"Content-Type": content_type, "Cache-Control": "max-age=31536000"})
    return path


def download(bucket, path):
    return _call("GET", f"object/authenticated/{bucket}/{path}").content


def delete(bucket, paths):
    paths = [p for p in paths if p]
    if paths:
        _call("DELETE", f"object/{bucket}", json={"prefixes": paths})


def public_url(path):
    return f"{settings.SUPABASE_URL}/storage/v1/object/public/{PRODUCT_IMAGES}/{path}" if path else None


def signed_url(bucket, path, seconds=600, download_name=None):
    if not path:
        return None
    signed = _call("POST", f"object/sign/{bucket}/{path}", json={"expiresIn": seconds}).json()["signedURL"]
    return f"{settings.SUPABASE_URL}/storage/v1{signed}" + (f"&download={download_name}" if download_name else "")


def signed_urls(bucket, paths, seconds=600):
    """Sign many private files with one request. Returns {path: url}; files that are gone are left out."""
    paths = [p for p in paths if p]
    if not paths:
        return {}
    rows = _call("POST", f"object/sign/{bucket}", json={"expiresIn": seconds, "paths": paths}).json()
    return {r["path"]: f"{settings.SUPABASE_URL}/storage/v1{r['signedURL']}" for r in rows if r.get("signedURL")}
