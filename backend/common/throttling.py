from rest_framework.throttling import ScopedRateThrottle, SimpleRateThrottle


class AnonThrottle(SimpleRateThrottle):
    scope = "anon"

    def get_cache_key(self, request, view):
        if request.user is not None:
            return None
        return self.cache_format % {"scope": self.scope, "ident": self.get_ident(request)}


class UserThrottle(SimpleRateThrottle):
    scope = "user"

    def get_cache_key(self, request, view):
        if request.user is None:
            return None
        return self.cache_format % {"scope": self.scope, "ident": request.user.id}


class ScopedThrottle(ScopedRateThrottle):
    """Extra limit for writes on views that set `throttle_scope`."""

    def allow_request(self, request, view):
        if request.method == "GET" and not getattr(view, "throttle_reads", False):
            return True
        return super().allow_request(request, view)

    def get_cache_key(self, request, view):
        ident = request.user.id if request.user is not None else self.get_ident(request)
        return self.cache_format % {"scope": self.scope, "ident": ident}
