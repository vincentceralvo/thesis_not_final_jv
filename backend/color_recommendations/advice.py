"""Optional written styling advice from the OpenAI API.

Only the undertone, the depth, color names and product names are sent: no photo, no name, no measurements. The colors
themselves come from palette.py, so the feature works the same with OpenAI switched off, just without this text.
"""
import logging

import httpx
from django.conf import settings

from common.api import DomainError

logger = logging.getLogger(__name__)
URL = "https://api.openai.com/v1/responses"
INSTRUCTIONS = (
    "You write short styling notes for a clothing shop. Use only the colors and products given. In plain text, without headings or lists, "
    "write three short paragraphs: how to combine the colors, one outfit idea with the products, and how to wear an alternative color. "
    "At most 130 words. Do not comment on the person's looks, body, ethnicity, age or health. Do not promise fit or exact color.")


def available():
    return bool(settings.OPENAI_API_KEY and settings.OPENAI_MODEL)


def write(undertone, depth, recommended, alternatives, products):
    if not available():
        raise DomainError("Written styling advice is not set up in this store.", "advice_unavailable", 503)
    facts = (f"Undertone: {undertone}\nDepth: {depth}\nRecommended colors: {', '.join(recommended)}\n"
             f"Alternative colors: {', '.join(alternatives)}\nProducts in these colors: {'; '.join(products) or 'none right now'}")
    try:
        response = httpx.post(URL, timeout=45, headers={"Authorization": f"Bearer {settings.OPENAI_API_KEY}"}, json={
            "model": settings.OPENAI_MODEL, "instructions": INSTRUCTIONS, "input": facts, "max_output_tokens": 1500, "store": False})
        response.raise_for_status()
        body = response.json()
        text = "".join(part["text"] for item in body["output"] if item["type"] == "message" for part in item["content"]
                       if part["type"] == "output_text").strip()
    except (httpx.HTTPError, KeyError, TypeError, ValueError) as exc:
        detail = exc.response.text[:300] if isinstance(exc, httpx.HTTPStatusError) else ""
        logger.error("OpenAI request failed: %s %s", type(exc).__name__, detail)
        raise DomainError("The styling advice could not be written. Please try again.", "advice_failed", 502) from exc
    if not text:
        raise DomainError("The styling advice could not be written. Please try again.", "advice_failed", 502)
    return text
