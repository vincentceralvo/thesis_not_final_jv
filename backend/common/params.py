"""Reading query parameters safely: a bad value gives a clear 400 instead of a database error."""
import uuid
from decimal import Decimal, InvalidOperation

from django.utils.dateparse import parse_date
from rest_framework.exceptions import ValidationError


def get_date(params, name):
    value = params.get(name)
    if not value:
        return None
    try:
        day = parse_date(value)
    except ValueError:
        day = None
    if not day:
        raise ValidationError({name: ["Use the format YYYY-MM-DD."]})
    return day


def get_decimal(params, name):
    value = params.get(name)
    if not value:
        return None
    try:
        number = Decimal(value)
    except InvalidOperation:
        number = Decimal("NaN")
    if not number.is_finite():
        raise ValidationError({name: ["Enter a number."]})
    return number


def get_uuids(params, name):
    try:
        return [uuid.UUID(part) for part in params.get(name, "").split(",") if part]
    except ValueError:
        raise ValidationError({name: ["This is not a valid id."]}) from None


def get_choice(params, name, choices):
    value = params.get(name)
    if value and value not in choices:
        raise ValidationError({name: [f"Choose one of: {', '.join(choices)}."]})
    return value or None


def in_dates(rows, params, field="created_at"):
    if start := get_date(params, "date_from"):
        rows = rows.filter(**{f"{field}__date__gte": start})
    if end := get_date(params, "date_to"):
        rows = rows.filter(**{f"{field}__date__lte": end})
    return rows
