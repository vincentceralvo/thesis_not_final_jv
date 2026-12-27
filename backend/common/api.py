"""The response envelope, pagination and error handling every endpoint shares."""
import logging
from decimal import Decimal

from django.core.exceptions import ObjectDoesNotExist
from django.db import IntegrityError
from django.http import Http404
from rest_framework import exceptions, status
from rest_framework.pagination import PageNumberPagination
from rest_framework.renderers import JSONRenderer
from rest_framework.response import Response
from rest_framework.utils.encoders import JSONEncoder

logger = logging.getLogger(__name__)


class DomainError(exceptions.APIException):
    """A request that is well formed but breaks a business rule."""

    status_code = status.HTTP_409_CONFLICT

    def __init__(self, message, code="conflict", status_code=None, details=None):
        super().__init__(message, code)
        self.details = details
        if status_code:
            self.status_code = status_code


class Encoder(JSONEncoder):
    """Money leaves the API as text ("1300.00"), so no reader rounds it."""

    def default(self, obj):
        return str(obj) if isinstance(obj, Decimal) else super().default(obj)


class EnvelopeRenderer(JSONRenderer):
    encoder_class = Encoder

    def render(self, data, accepted_media_type=None, renderer_context=None):
        response = (renderer_context or {}).get("response")
        if response is not None and response.status_code == 204:
            return b""
        if not (isinstance(data, dict) and data.get("success") in (True, False) and ("error" in data or "data" in data)):
            data = {"success": True, "data": data}
        return super().render(data, accepted_media_type, renderer_context)


class Pagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 100

    def get_paginated_response(self, data):
        return Response({
            "success": True,
            "data": data,
            "meta": {
                "page": self.page.number,
                "page_size": self.get_page_size(self.request),
                "total": self.page.paginator.count,
                "pages": self.page.paginator.num_pages,
            },
        })

    def get_paginated_response_schema(self, schema):
        integer = {"type": "integer"}
        return {
            "type": "object",
            "properties": {
                "success": {"type": "boolean"},
                "data": schema,
                "meta": {"type": "object", "properties": dict.fromkeys(("page", "page_size", "total", "pages"), integer)},
            },
        }


def error_body(code, message, details=None):
    return {"success": False, "error": {"code": code, "message": message, "details": details or {}}}


def _first_message(detail):
    while isinstance(detail, (dict, list)) and detail:
        detail = next(iter(detail.values())) if isinstance(detail, dict) else detail[0]
    return str(detail) if detail else "Check the highlighted fields."


def exception_handler(exc, context):
    if isinstance(exc, (Http404, ObjectDoesNotExist)):
        exc = exceptions.NotFound()
    if isinstance(exc, IntegrityError):
        logger.warning("Integrity error in %s: %s", context["view"].__class__.__name__, exc)
        text = str(exc)
        if "inventory_quantity_not_negative" in text:
            exc = DomainError("There is not enough stock for this change.", "insufficient_stock")
        elif "Refunds cannot exceed payments" in text:
            exc = DomainError("Refunds cannot be more than the payments received.", "refund_exceeds_payments")
        elif "unique constraint" in text:
            exc = DomainError("A record with these details already exists.", "duplicate")
        elif "foreign key" in text:
            exc = DomainError("This record is linked to other records, so it can't be changed this way.", "in_use")
        else:
            exc = DomainError("This change would break a data rule.", "integrity_error")
    if not isinstance(exc, exceptions.APIException):
        logger.exception("Unhandled error in %s", context["view"].__class__.__name__, exc_info=exc)
        return Response(error_body("server_error", "Something went wrong on our side. Please try again."), status=500)

    headers = {}
    if getattr(exc, "auth_header", None):
        headers["WWW-Authenticate"] = exc.auth_header
    if getattr(exc, "wait", None):
        headers["Retry-After"] = str(int(exc.wait))
    if isinstance(exc, exceptions.ValidationError):
        body = error_body("validation_error", _first_message(exc.detail),
                          exc.detail if isinstance(exc.detail, dict) else {"non_field_errors": exc.detail})
    else:
        code = exc.get_codes() if isinstance(exc.get_codes(), str) else exc.default_code
        body = error_body(code, str(exc.detail), getattr(exc, "details", None))
    return Response(body, status=exc.status_code, headers=headers)
