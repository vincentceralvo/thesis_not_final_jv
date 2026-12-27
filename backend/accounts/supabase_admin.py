"""Supabase Auth admin calls that need the secret key."""
import logging

import httpx
from django.conf import settings

from common.api import DomainError

logger = logging.getLogger(__name__)


def _call(method, path, **kwargs):
    headers = {"apikey": settings.SUPABASE_SECRET_KEY, "Authorization": f"Bearer {settings.SUPABASE_SECRET_KEY}"}
    try:
        return httpx.request(method, f"{settings.SUPABASE_URL}/auth/v1/{path}", headers=headers, timeout=20, **kwargs)
    except httpx.HTTPError as exc:
        logger.error("Supabase Auth admin call failed: %s", type(exc).__name__)
        raise DomainError("The sign-in service is not responding. Please try again.", "auth_unavailable", 503) from exc


def invite(email, full_name):
    """Email an invitation. The person sets their own password from the link."""
    response = _call("POST", "invite", params={"redirect_to": f"{settings.FRONTEND_URL}/auth/callback?next=/reset-password"},
                     json={"email": email, "data": {"full_name": full_name}})
    if response.status_code == 422:
        raise DomainError("An account with this email already exists. Change its role instead.", "email_exists")
    if response.is_error:
        logger.error("Invite failed: %s %s", response.status_code, response.text[:300])
        raise DomainError("The invitation could not be sent.", "invite_failed", 502)
    return response.json()["id"]
