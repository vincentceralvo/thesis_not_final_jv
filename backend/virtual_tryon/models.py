from django.db import models

from common.db import TimeStamped, UUIDModel


class TryOnSession(TimeStamped):
    QUEUED, PROCESSING, COMPLETED, FAILED = "queued", "processing", "completed", "failed"
    ACTIVE = (QUEUED, PROCESSING)

    customer = models.ForeignKey("customers.Customer", models.CASCADE, related_name="tryons")
    product = models.ForeignKey("products.Product", models.SET_NULL, null=True, related_name="+")
    product_name = models.TextField()
    consent = models.ForeignKey("customers.ConsentRecord", models.RESTRICT, related_name="+")
    status = models.TextField(default=QUEUED)
    stage = models.TextField(default="queued")
    progress = models.IntegerField(default=0)
    cloth_type = models.TextField()
    seed = models.BigIntegerField()
    inference_job_id = models.TextField(null=True)
    error_code = models.TextField(null=True)
    error_message = models.TextField(null=True)
    attempts = models.IntegerField(default=0)
    inference_ms = models.IntegerField(null=True)
    is_saved = models.BooleanField(default=False)
    locked_until = models.DateTimeField(null=True)
    started_at = models.DateTimeField(null=True)
    completed_at = models.DateTimeField(null=True)
    expires_at = models.DateTimeField()

    class Meta(TimeStamped.Meta):
        db_table = "tryon_sessions"
        ordering = ["-created_at"]


class TryOnImage(UUIDModel):
    session = models.ForeignKey(TryOnSession, models.CASCADE, related_name="images")
    kind = models.TextField()
    bucket = models.TextField()
    storage_path = models.TextField()
    width = models.IntegerField()
    height = models.IntegerField()

    class Meta(UUIDModel.Meta):
        db_table = "tryon_images"


class TryOnResult(UUIDModel):
    session = models.OneToOneField(TryOnSession, models.CASCADE, related_name="result")
    storage_path = models.TextField()
    width = models.IntegerField()
    height = models.IntegerField()
    model_version = models.TextField()
    parameters = models.JSONField(default=dict)

    class Meta(UUIDModel.Meta):
        db_table = "tryon_results"


class TryOnUsage(models.Model):
    pk = models.CompositePrimaryKey("customer_id", "day")
    customer = models.ForeignKey("customers.Customer", models.CASCADE, related_name="+")
    day = models.DateField()
    count = models.IntegerField(default=0)

    class Meta:
        managed = False
        db_table = "tryon_usage"
