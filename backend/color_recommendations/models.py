from django.db import models

from common.db import TimeStamped, UUIDModel

UNDERTONES = ("warm", "cool", "neutral")


class SkinToneAnalysis(TimeStamped):
    """Measurements only. The photo is analyzed in memory and never stored."""

    customer = models.ForeignKey("customers.Customer", models.CASCADE, related_name="analyses")
    consent = models.ForeignKey("customers.ConsentRecord", models.RESTRICT, related_name="+")
    lab_l = models.FloatField()
    lab_a = models.FloatField()
    lab_b = models.FloatField()
    skin_hex = models.TextField()
    hue_angle = models.FloatField()
    ita = models.FloatField()
    depth = models.TextField()
    estimated_undertone = models.TextField()
    undertone_override = models.TextField(null=True)
    confidence = models.FloatField()
    metrics = models.JSONField(default=dict)
    algorithm_version = models.TextField()
    styling_advice = models.JSONField(null=True)
    is_saved = models.BooleanField(default=False)

    class Meta(TimeStamped.Meta):
        db_table = "skin_tone_analyses"
        ordering = ["-created_at"]

    @property
    def undertone(self):
        return self.undertone_override or self.estimated_undertone


class ColorRecommendation(UUIDModel):
    analysis = models.ForeignKey(SkinToneAnalysis, models.CASCADE, related_name="colors")
    kind = models.TextField()
    rank = models.IntegerField()
    name = models.TextField()
    hex = models.TextField()
    score = models.FloatField()
    explanation = models.TextField()

    class Meta(UUIDModel.Meta):
        db_table = "color_recommendations"
        ordering = ["-kind", "rank"]  # recommended before alternative


class SavedPalette(TimeStamped):
    customer = models.ForeignKey("customers.Customer", models.CASCADE, related_name="palettes")
    analysis = models.ForeignKey(SkinToneAnalysis, models.SET_NULL, null=True, related_name="+")
    name = models.CharField(max_length=80)
    undertone = models.TextField()
    colors = models.JSONField()

    class Meta(TimeStamped.Meta):
        db_table = "saved_color_palettes"
        ordering = ["-created_at"]
