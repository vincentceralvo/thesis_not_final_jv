from rest_framework import serializers

from .models import UNDERTONES, ColorRecommendation, SavedPalette, SkinToneAnalysis


class ColorSerializer(serializers.ModelSerializer):
    class Meta:
        model = ColorRecommendation
        fields = ["name", "hex", "explanation", "score"]


class AnalysisSerializer(serializers.ModelSerializer):
    undertone = serializers.CharField(read_only=True)
    undertone_override = serializers.ChoiceField(UNDERTONES, allow_null=True, required=False)
    recommended = serializers.SerializerMethodField()
    alternatives = serializers.SerializerMethodField()
    measurements = serializers.SerializerMethodField()
    warnings = serializers.SerializerMethodField()

    class Meta:
        model = SkinToneAnalysis
        fields = ["id", "skin_hex", "depth", "undertone", "estimated_undertone", "undertone_override", "confidence", "measurements", "warnings",
                  "recommended", "alternatives", "styling_advice", "is_saved", "algorithm_version", "created_at"]
        read_only_fields = ["skin_hex", "depth", "estimated_undertone", "confidence", "styling_advice", "algorithm_version", "created_at"]

    def _colors(self, analysis, kind):
        return ColorSerializer([c for c in analysis.colors.all() if c.kind == kind], many=True).data

    def get_recommended(self, analysis) -> list[dict]:
        return self._colors(analysis, "recommended")

    def get_alternatives(self, analysis) -> list[dict]:
        return self._colors(analysis, "alternative")

    def get_measurements(self, analysis) -> dict:
        return {"lab": [analysis.lab_l, analysis.lab_a, analysis.lab_b], "hue_angle": analysis.hue_angle, "ita": analysis.ita,
                "limits": analysis.metrics.get("limits")}

    def get_warnings(self, analysis) -> list[str]:
        return analysis.metrics.get("warnings", [])


class PaletteSerializer(serializers.ModelSerializer):
    analysis_id = serializers.UUIDField()

    class Meta:
        model = SavedPalette
        fields = ["id", "analysis_id", "name", "undertone", "colors", "created_at"]
        read_only_fields = ["undertone", "colors"]

    def validate(self, data):
        customer_id = self.context["request"].user.customer_id
        analysis = SkinToneAnalysis.objects.filter(pk=data["analysis_id"], customer_id=customer_id).first()
        if not analysis:
            raise serializers.ValidationError({"analysis_id": "This analysis no longer exists."})
        if SavedPalette.objects.filter(customer_id=customer_id, name=data["name"]).exists():
            raise serializers.ValidationError({"name": "You already have a palette with this name."})
        colors = [{"name": c.name, "hex": c.hex} for c in analysis.colors.all() if c.kind == "recommended"]
        return {"analysis": analysis, "name": data["name"], "undertone": analysis.undertone, "colors": colors, "customer_id": customer_id}
