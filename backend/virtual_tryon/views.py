from django.http import HttpResponse
from drf_spectacular.utils import OpenApiTypes, extend_schema
from rest_framework import serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from common import storage
from common.api import DomainError

from . import services
from .models import TryOnSession
from .serializers import StartSerializer, TryOnSerializer, present


class TryOnStatusView(APIView):
    access = "customer"

    @extend_schema(responses={200: dict}, summary="Whether try-on is available, and how many are left today")
    def get(self, request):
        return Response(services.limits(request.user.customer_id))


class SaveSerializer(serializers.Serializer):
    is_saved = serializers.BooleanField()


class TryOnViewSet(viewsets.GenericViewSet):
    """Virtual try-on with CatVTON. Customers see their own sessions only; staff have no access."""

    access = "customer"
    serializer_class = TryOnSerializer
    queryset = TryOnSession.objects.none()
    throttle_scope = None

    def get_queryset(self):
        mine = TryOnSession.objects.filter(customer_id=self.request.user.customer_id)
        return mine.select_related("product", "result").prefetch_related("images")

    def _one(self, session, code=200):
        return Response(present([self.get_queryset().get(pk=session.pk)])[0], status=code)

    def list(self, request):
        return self.get_paginated_response(present(self.paginate_queryset(self.get_queryset())))

    @extend_schema(request={"multipart/form-data": StartSerializer}, responses={202: TryOnSerializer}, summary="Start a try-on")
    def create(self, request):
        serializer = StartSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        session = services.start(request.user.customer_id, data["product_id"], data.get("color_id"), data.get("photo"), data.get("previous_id"))
        return self._one(session, status.HTTP_202_ACCEPTED)

    def retrieve(self, request, pk=None):
        """Also checks progress with the image service, so a page can poll this until `status` is completed or failed."""
        return self._one(services.sync(self.get_object()))

    def destroy(self, request, pk=None):
        services.delete(self.get_queryset().filter(pk=self.get_object().pk))
        return Response(status=status.HTTP_204_NO_CONTENT)

    @extend_schema(summary="Delete all my try-on photos and results", responses={204: None})
    def clear(self, request):
        services.delete(self.get_queryset())
        return Response(status=status.HTTP_204_NO_CONTENT)

    @extend_schema(request=None, responses={202: TryOnSerializer}, summary="Run a failed try-on again")
    @action(detail=True, methods=["post"], throttle_scope="ai")
    def retry(self, request, pk=None):
        return self._one(services.retry(request.user.customer_id, self.get_object().pk), status.HTTP_202_ACCEPTED)

    @extend_schema(request=SaveSerializer, summary="Keep a result, or let it expire")
    @action(detail=True, methods=["post"])
    def save(self, request, pk=None):
        serializer = SaveSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        session = self.get_object()
        if session.status != TryOnSession.COMPLETED:
            raise DomainError("Only a finished try-on can be saved.", "not_completed")
        self.get_queryset().filter(pk=session.pk).update(is_saved=serializer.validated_data["is_saved"])
        return self._one(session)

    @extend_schema(responses={(200, "image/jpeg"): OpenApiTypes.BINARY}, summary="Download the result")
    @action(detail=True)
    def download(self, request, pk=None):
        session = self.get_object()
        if not hasattr(session, "result"):
            raise DomainError("This try-on has no result to download.", "not_completed")
        response = HttpResponse(storage.download(storage.TRYON_RESULTS, session.result.storage_path), content_type="image/jpeg")
        response["Content-Disposition"] = f'attachment; filename="try-on-{session.created_at:%Y%m%d-%H%M}.jpg"'
        response["Cache-Control"] = "private, no-store"
        return response
