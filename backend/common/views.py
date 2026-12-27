from django.db import connection
from django.http import JsonResponse
from drf_spectacular.utils import extend_schema
from rest_framework.response import Response
from rest_framework.views import APIView

from .api import error_body


class HealthView(APIView):
    access = "public"
    authentication_classes = []
    throttle_classes = []

    @extend_schema(responses={200: dict}, summary="Check that the API and database respond")
    def get(self, request):
        with connection.cursor() as cursor:
            cursor.execute("select 1")
        return Response({"status": "ok"})


def not_found(request, exception=None):
    return JsonResponse(error_body("not_found", "This address does not exist."), status=404)


def server_error(request):
    return JsonResponse(error_body("server_error", "Something went wrong on our side. Please try again."), status=500)
