"""Access control. Each view declares `access`; a view that declares nothing is refused.

access = "public" | "user" | "customer" | "<permission key>", or a dict from action (viewsets)
or HTTP method (plain views) to one of those.
"""
from rest_framework.permissions import BasePermission


class DeclaredAccess(BasePermission):
    def has_permission(self, request, view):
        rule = getattr(view, "access", None)
        if isinstance(rule, dict):
            rule = rule.get(getattr(view, "action", None) or request.method.lower(), rule.get("*"))
        if rule is None:
            return False
        if rule == "public":
            return True
        user = request.user
        if user is None:
            return False
        if rule == "user":
            return True
        if rule == "customer":
            return user.customer_id is not None
        return user.has_perm(rule)


class PublicAccess(BasePermission):
    def has_permission(self, request, view):
        return True
