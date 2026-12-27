from django.utils import timezone
from rest_framework import serializers

from accounts.models import Profile
from common import storage

from .models import ProductionJob, ProductionUpdate


class UpdateSerializer(serializers.ModelSerializer):
    created_by = serializers.CharField(source="created_by.display_name", default=None, read_only=True)

    class Meta:
        model = ProductionUpdate
        fields = ["id", "status", "progress", "note", "visible_to_customer", "created_by", "created_at"]


class JobListSerializer(serializers.ModelSerializer):
    order_number = serializers.CharField(source="order.order_number")
    order_status = serializers.CharField(source="order.status")
    order_type = serializers.CharField(source="order.order_type")
    items = serializers.SerializerMethodField()
    assignees = serializers.SerializerMethodField()
    is_overdue = serializers.SerializerMethodField()

    class Meta:
        model = ProductionJob
        fields = ["id", "order_id", "order_number", "order_status", "order_type", "status", "progress", "due_date", "started_at",
                  "completed_at", "items", "assignees", "is_overdue", "created_at"]

    def get_items(self, job) -> list[dict]:
        return [{"name": i.product_name, "color": i.color_name, "size": i.size_name, "quantity": i.quantity} for i in job.order.items.all()]

    def get_assignees(self, job) -> list[dict]:
        return [{"id": a.staff_id, "name": a.staff.display_name} for a in job.assignments.all() if a.unassigned_at is None]

    def get_is_overdue(self, job) -> bool:
        return bool(job.due_date and job.due_date < timezone.localdate() and job.status in ProductionJob.OPEN)


class JobDetailSerializer(JobListSerializer):
    """What the workshop needs. Customer names and contacts are left out."""

    updates = UpdateSerializer(many=True)
    request = serializers.SerializerMethodField()
    customer_note = serializers.CharField(source="order.customer_note")

    class Meta(JobListSerializer.Meta):
        fields = [*JobListSerializer.Meta.fields, "updates", "request", "customer_note"]

    def get_request(self, job) -> dict | None:
        request = getattr(job.order, "custom_request", None)
        if not request:
            return None
        return {"title": request.title, "description": request.description, "measurements": request.measurements,
                "color_note": request.color_note, "size_note": request.size_note,
                "images": [storage.signed_url(storage.CUSTOM_REFERENCES, i.storage_path) for i in request.images.all()]}


class JobChangeSerializer(serializers.Serializer):
    due_date = serializers.DateField(allow_null=True, required=False)
    staff_ids = serializers.PrimaryKeyRelatedField(
        many=True, required=False,
        queryset=Profile.objects.filter(is_active=True, role__permissions="production.update"))


class UpdateCreateSerializer(serializers.Serializer):
    status = serializers.ChoiceField([ProductionJob.IN_PROGRESS, ProductionJob.ON_HOLD, ProductionJob.QUALITY_CHECK])
    progress = serializers.IntegerField(min_value=0, max_value=100)
    note = serializers.CharField(max_length=1000, allow_blank=True, required=False, default="")
    visible_to_customer = serializers.BooleanField(default=False)
