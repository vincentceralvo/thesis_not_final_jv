from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import Profile
from common.api import DomainError
from common.audit import audit
from common.params import get_choice, get_uuids
from orders.models import Order
from orders.services import change_status

from .models import ProductionAssignment, ProductionJob, ProductionUpdate
from .serializers import JobChangeSerializer, JobDetailSerializer, JobListSerializer, UpdateCreateSerializer

ORDER_STATUS = {ProductionJob.IN_PROGRESS: Order.IN_PRODUCTION, ProductionJob.QUALITY_CHECK: Order.QUALITY_CHECKING}


class JobViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Production queue. Production staff see the jobs assigned to them; managers see every job."""

    access = {"list": "production.view", "retrieve": "production.view", "updates": "production.update", "partial_update": "production.manage"}
    queryset = ProductionJob.objects.none()

    def get_serializer_class(self):
        return JobListSerializer if self.action == "list" else JobDetailSerializer

    def get_queryset(self):
        user, params = self.request.user, self.request.query_params
        rows = ProductionJob.objects.select_related("order__custom_request").prefetch_related("order__items", "assignments__staff")
        if not user.has_perm("production.manage"):
            rows = rows.filter(pk__in=ProductionAssignment.objects.filter(staff=user.id, unassigned_at=None).values("job"))
        if self.action != "list":
            return rows.prefetch_related("updates__created_by", "order__custom_request__images")
        if search := params.get("search", "").strip():
            rows = rows.filter(Q(order__order_number__icontains=search) | Q(order__items__product_name__icontains=search)).distinct()
        state = get_choice(params, "status", ["open", "overdue", *ProductionJob.STATUSES])
        if state in ("open", "overdue"):
            rows = rows.filter(status__in=ProductionJob.OPEN)
        elif state:
            rows = rows.filter(status=state)
        if state == "overdue":
            rows = rows.filter(due_date__lt=timezone.localdate())
        if staff := get_uuids(params, "staff"):
            rows = rows.filter(pk__in=ProductionAssignment.objects.filter(staff__in=staff, unassigned_at=None).values("job"))
        return rows

    @extend_schema(parameters=[OpenApiParameter(n) for n in ("search", "status", "staff")])
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)

    @extend_schema(request=JobChangeSerializer, responses=JobDetailSerializer, summary="Set the due date and assigned staff")
    def partial_update(self, request, pk=None):
        job = self.get_object()
        serializer = JobChangeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        with transaction.atomic():
            job = ProductionJob.objects.select_for_update().get(pk=job.pk)
            if job.status not in ProductionJob.OPEN:
                raise DomainError("This job is already closed.", "invalid_transition")
            if "due_date" in data:
                job.due_date = data["due_date"]
                job.save(update_fields=["due_date"])
            if "staff_ids" in data:
                wanted = {p.id for p in data["staff_ids"]}
                active = job.assignments.filter(unassigned_at=None)
                current = set(active.values_list("staff_id", flat=True))
                active.exclude(staff__in=wanted).update(unassigned_at=timezone.now())
                ProductionAssignment.objects.bulk_create(
                    [ProductionAssignment(job=job, staff_id=i, assigned_by_id=request.user.id) for i in wanted - current])
            audit(request, "production.assign", job, {"due_date": job.due_date, "staff": [p.display_name for p in data.get("staff_ids", [])]})
        return Response(JobDetailSerializer(self.get_object()).data)

    @extend_schema(request=UpdateCreateSerializer, responses=JobDetailSerializer,
                   summary="Record progress. Starting work or sending it to quality check also moves the order.")
    @action(detail=True, methods=["post"])
    def updates(self, request, pk=None):
        job = self.get_object()
        serializer = UpdateCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        with transaction.atomic():
            order = Order.objects.select_for_update().get(pk=job.order_id)  # same lock order as change_status
            job = ProductionJob.objects.select_for_update().get(pk=job.pk)
            if job.status not in ProductionJob.OPEN:
                raise DomainError("This job is already closed.", "invalid_transition")
            if data["status"] == ProductionJob.ON_HOLD and not data["note"].strip():
                raise DomainError("Say why the work is on hold.", "reason_required", 400)
            target = ORDER_STATUS.get(data["status"])
            if target and order.status != target:
                if target == Order.QUALITY_CHECKING and order.status == Order.CONFIRMED:
                    raise DomainError("Start production before sending it to quality check.", "invalid_transition")
                change_status(request.user, order.pk, target, data["note"] if data["visible_to_customer"] else "")
            job.refresh_from_db()
            job.status, job.progress = data["status"], data["progress"]
            job.started_at = job.started_at or timezone.now()
            job.save()
            ProductionUpdate.objects.create(job=job, created_by_id=request.user.id, **data)
            audit(request, "production.update", job, {"order_number": order.order_number, "status": job.status, "progress": job.progress})
        return Response(JobDetailSerializer(self.get_object()).data)


class ProductionStaffView(APIView):
    access = "production.manage"

    @extend_schema(responses={200: list[dict]}, summary="Staff who can be assigned to production jobs")
    def get(self, request):
        rows = Profile.objects.filter(is_active=True, role__permissions="production.update").select_related("role")
        return Response([{"id": p.id, "name": p.display_name, "role": p.role.name} for p in rows])
