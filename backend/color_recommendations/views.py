from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from products.serializers import CatalogSerializer
from products.views import with_details

from . import advice, services
from .models import SavedPalette, SkinToneAnalysis
from .serializers import AnalysisSerializer, PaletteSerializer

PHOTO = {"multipart/form-data": {"type": "object", "properties": {"photo": {"type": "string", "format": "binary"}}}}


class AnalysisViewSet(mixins.DestroyModelMixin, mixins.RetrieveModelMixin, mixins.ListModelMixin, viewsets.GenericViewSet):
    """Skin-tone analyses and the colors recommended from them. Customers see their own only; staff have no access."""

    access = "customer"
    serializer_class = AnalysisSerializer
    queryset = SkinToneAnalysis.objects.none()
    throttle_scope = None

    def get_queryset(self):
        rows = SkinToneAnalysis.objects.filter(customer_id=self.request.user.customer_id).prefetch_related("colors")
        return rows.filter(is_saved=True) if self.request.query_params.get("saved") == "true" else rows

    def _one(self, pk, code=200):
        return Response(self.get_serializer(self.get_queryset().get(pk=pk)).data, status=code)

    @extend_schema(request=PHOTO, responses={201: AnalysisSerializer}, summary="Analyze a photo of a face. The photo is not stored")
    def create(self, request):
        return self._one(services.analyze(request.user.customer_id, request.FILES.get("photo")).pk, status.HTTP_201_CREATED)

    @extend_schema(summary="Save the analysis, or correct the undertone (null returns to the measured one)")
    def partial_update(self, request, pk=None):
        analysis = self.get_object()
        serializer = self.get_serializer(analysis, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        if "undertone_override" in serializer.validated_data:
            services.set_undertone(analysis, serializer.validated_data["undertone_override"])
        if "is_saved" in serializer.validated_data:
            self.get_queryset().filter(pk=analysis.pk).update(is_saved=serializer.validated_data["is_saved"])
        return self._one(analysis.pk)

    @extend_schema(responses=CatalogSerializer(many=True), summary="Products in stock in the recommended colors")
    @action(detail=True)
    def products(self, request, pk=None):
        matches = services.color_matches(self.get_object())
        page = self.paginate_queryset(with_details(services.matching_products(matches).order_by("-is_featured", "-created_at")))
        data = CatalogSerializer(page, many=True, context={"colors": set(matches)}).data
        for row, product in zip(data, page, strict=True):
            orderable = {v.color_id for v in product.variants.all() if v.is_active and (
                product.product_type == product.MADE_TO_ORDER or getattr(getattr(v, "stock", None), "quantity", 0) > 0)}
            row["matches"] = [
                {"color_id": c["id"], "color": c["name"], "hex": c["hex"], "recommended": matches[key][0]["name"], "difference": matches[key][1]}
                for key in orderable if key in matches for c in row["colors"] if str(c["id"]) == str(key)]
        return self.get_paginated_response(data)

    @extend_schema(responses={200: dict}, summary="Ids of catalog colors that match, to filter the catalog with")
    @action(detail=True, url_path="catalog-colors")
    def catalog_colors(self, request, pk=None):
        return Response([{"id": key, "recommended": rec["name"], "difference": diff}
                         for key, (rec, diff) in services.color_matches(self.get_object()).items()])

    @extend_schema(request=None, responses=AnalysisSerializer, summary="Written styling advice from OpenAI, if it is set up")
    @action(detail=True, methods=["post"], throttle_scope="ai")
    def advice(self, request, pk=None):
        analysis = self.get_object()
        if not analysis.styling_advice:
            colors = {kind: [c.name for c in analysis.colors.all() if c.kind == kind] for kind in ("recommended", "alternative")}
            products = services.matching_products(services.color_matches(analysis)).values_list("name", flat=True)[:8]
            text = advice.write(analysis.undertone, analysis.depth, colors["recommended"], colors["alternative"], list(products))
            self.get_queryset().filter(pk=analysis.pk).update(styling_advice={"text": text, "written_at": timezone.now().isoformat()})
        return self._one(analysis.pk)


class PaletteViewSet(mixins.CreateModelMixin, mixins.DestroyModelMixin, mixins.ListModelMixin, viewsets.GenericViewSet):
    access = "customer"
    serializer_class = PaletteSerializer
    queryset = SavedPalette.objects.none()
    pagination_class = None

    def get_queryset(self):
        return SavedPalette.objects.filter(customer_id=self.request.user.customer_id)
