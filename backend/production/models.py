from django.db import models

from common.db import ColumnDefault, TimeStamped, UUIDModel


class ProductionJob(TimeStamped):
    QUEUED, IN_PROGRESS, ON_HOLD, QUALITY_CHECK, DONE, CANCELLED = STATUSES = (
        "queued", "in_progress", "on_hold", "quality_check", "done", "cancelled")
    OPEN = (QUEUED, IN_PROGRESS, ON_HOLD, QUALITY_CHECK)

    order = models.OneToOneField("orders.Order", models.CASCADE, related_name="production_job")
    status = models.TextField(default=QUEUED)
    progress = models.IntegerField(default=0)
    due_date = models.DateField(null=True)
    started_at = models.DateTimeField(null=True)
    completed_at = models.DateTimeField(null=True)

    class Meta(TimeStamped.Meta):
        db_table = "production_jobs"
        ordering = [models.F("due_date").asc(nulls_last=True), "created_at"]


class ProductionAssignment(UUIDModel):
    job = models.ForeignKey(ProductionJob, models.CASCADE, related_name="assignments")
    staff = models.ForeignKey("accounts.Profile", models.RESTRICT, related_name="production_assignments")
    assigned_by = models.ForeignKey("accounts.Profile", models.SET_NULL, null=True, related_name="+", db_column="assigned_by")
    assigned_at = models.DateTimeField(db_default=models.functions.Now(), editable=False)
    unassigned_at = models.DateTimeField(null=True)

    class Meta(UUIDModel.Meta):
        db_table = "production_assignments"
        ordering = ["assigned_at"]


class ProductionUpdate(UUIDModel):
    job = models.ForeignKey(ProductionJob, models.CASCADE, related_name="updates")
    status = models.TextField()
    progress = models.IntegerField()
    note = models.TextField(default="")
    visible_to_customer = models.BooleanField(default=False)
    created_by = models.ForeignKey("accounts.Profile", models.SET_NULL, null=True, related_name="+", db_column="created_by")
    created_at = models.DateTimeField(db_default=ColumnDefault(), editable=False)

    class Meta(UUIDModel.Meta):
        db_table = "production_updates"
        ordering = ["-created_at"]
