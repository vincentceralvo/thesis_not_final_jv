from rest_framework.settings import api_settings

from .models import AuditLog


def client_ip(request):
    """The address as seen by the outermost trusted proxy (NUM_PROXIES), which a client can't forge."""
    forwarded = [part.strip() for part in request.META.get("HTTP_X_FORWARDED_FOR", "").split(",") if part.strip()]
    proxies = api_settings.NUM_PROXIES
    if forwarded and proxies:
        return forwarded[-min(proxies, len(forwarded))]
    return request.META.get("REMOTE_ADDR") or None


def audit(request, action, entity, details=None):
    user = request.user
    AuditLog.objects.create(
        actor_id=user.id if user else None,
        actor_email=user.email if user else "",
        action=action,
        entity_type=entity if isinstance(entity, str) else entity._meta.db_table,
        entity_id="" if isinstance(entity, str) else str(entity.pk),
        details=details or {},
        ip_address=client_ip(request),
    )
