from django.core.serializers.json import DjangoJSONEncoder
from django.db import models

from common.db import UUIDModel


class GeneratedReport(UUIDModel):
    """A record of each export: who took which data out, and when."""

    report_type = models.TextField()
    format = models.TextField()
    parameters = models.JSONField(default=dict, encoder=DjangoJSONEncoder)
    row_count = models.IntegerField()
    generated_by = models.ForeignKey("accounts.Profile", models.SET_NULL, null=True, related_name="+", db_column="generated_by")
    created_at = models.DateTimeField(db_default=models.functions.Now(), editable=False)

    class Meta(UUIDModel.Meta):
        db_table = "generated_reports"
        ordering = ["-created_at"]
