import logging
import time

logger = logging.getLogger("request")


class RequestLogMiddleware:
    """One line per request. Query strings are left out because they can hold search terms and tokens."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        start = time.monotonic()
        response = self.get_response(request)
        if request.path != "/api/v1/health":
            logger.info("%s %s %s %dms", request.method, request.path, response.status_code, (time.monotonic() - start) * 1000)
        return response
