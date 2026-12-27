import uuid

from django.db import transaction
from django.db.models import Count, Q
from django.utils import timezone
from django.utils.dateparse import parse_date
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from common import storage
from common.api import DomainError
from common.audit import audit
from common.images import clean_image
from common.models import AuditLog, SystemSetting
from customers.models import ConsentRecord

from . import supabase_admin
from .models import Permission, Profile, Role, RolePermission
from .serializers import (
    AuditLogSerializer,
    ConsentSerializer,
    InviteSerializer,
    MeSerializer,
    PermissionSerializer,
    RoleSerializer,
    SettingSerializer,
    UserSerializer,
)


class StoreView(APIView):
    """Settings the public pages need."""

    access = "public"
    KEYS = ("store_name", "currency", "pickup_address", "contact_email", "privacy_policy_version", "tryon_retention_days")

    @extend_schema(responses={200: dict}, summary="Public store details")
    def get(self, request):
        return Response(dict(SystemSetting.objects.filter(key__in=self.KEYS).values_list("key", "value")))


class MeView(APIView):
    access = "user"

    @extend_schema(responses=MeSerializer, summary="The signed-in person's profile, role and permissions")
    def get(self, request):
        return Response(MeSerializer(request.user.profile, context={"request": request}).data)

    @extend_schema(request=MeSerializer, responses=MeSerializer)
    def patch(self, request):
        serializer = MeSerializer(request.user.profile, data=request.data, partial=True, context={"request": request})
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            serializer.save()
        return Response(serializer.data)


class AvatarView(APIView):
    access = "user"
    throttle_scope = "upload"

    def _replace(self, request, path):
        profile = request.user.profile
        old, profile.avatar_path = profile.avatar_path, path
        profile.save(update_fields=["avatar_path"])
        storage.delete(storage.PROFILE_IMAGES, [old])
        return Response(MeSerializer(profile, context={"request": request}).data)

    @extend_schema(request={"multipart/form-data": {"type": "object", "properties": {"image": {"type": "string", "format": "binary"}}}},
                   responses=MeSerializer)
    def post(self, request):
        image = clean_image(request.FILES.get("image"), min_side=100, max_side=512)
        path = f"{request.user.id}/{uuid.uuid4()}.jpg"
        storage.upload(storage.PROFILE_IMAGES, path, image.content)
        return self._replace(request, path)

    @extend_schema(responses=MeSerializer)
    def delete(self, request):
        return self._replace(request, None)


class ConsentView(APIView):
    """Consent to photo processing. The AI endpoints refuse a photo without an active consent."""

    access = "customer"

    @extend_schema(responses=ConsentSerializer(many=True))
    def get(self, request):
        rows = ConsentRecord.objects.filter(customer_id=request.user.customer_id, revoked_at=None)
        return Response(ConsentSerializer(rows, many=True).data)

    @extend_schema(request=ConsentSerializer, responses={201: ConsentSerializer})
    def post(self, request):
        serializer = ConsentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        purpose, version = serializer.validated_data["purpose"], SystemSetting.get("privacy_policy_version")
        with transaction.atomic():
            active = ConsentRecord.objects.select_for_update().filter(
                customer_id=request.user.customer_id, purpose=purpose, revoked_at=None).first()
            if active and active.policy_version != version:
                active.revoked_at = timezone.now()
                active.save(update_fields=["revoked_at"])
                active = None
            if not active:
                active = ConsentRecord.objects.create(customer_id=request.user.customer_id, purpose=purpose, policy_version=version)
        return Response(ConsentSerializer(active).data, status=status.HTTP_201_CREATED)


class ConsentDetailView(APIView):
    access = "customer"

    @extend_schema(responses={204: None}, summary="Withdraw consent")
    def delete(self, request, purpose):
        ConsentRecord.objects.filter(customer_id=request.user.customer_id, purpose=purpose, revoked_at=None).update(
            revoked_at=timezone.now())
        return Response(status=status.HTTP_204_NO_CONTENT)


class UserViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Accounts, roles and access. Administrators only."""

    access = "staff.manage"
    serializer_class = UserSerializer

    def get_queryset(self):
        rows = Profile.objects.select_related("role")
        params = self.request.query_params
        if search := params.get("search", "").strip():
            rows = rows.filter(Q(full_name__icontains=search) | Q(email__icontains=search))
        if role := params.get("role"):
            rows = rows.filter(role__key=role)
        if params.get("staff") == "true":
            rows = rows.filter(role__is_staff=True)
        return rows

    @extend_schema(request=UserSerializer, responses=UserSerializer, summary="Change a user's role or active state")
    def partial_update(self, request, pk=None):
        with transaction.atomic():
            # Lock administrators so two requests can't each remove "the other" last one.
            admins = list(Profile.objects.select_for_update().filter(role__key=Role.ADMINISTRATOR, is_active=True)
                          .values_list("id", flat=True))
            user = Profile.objects.select_related("role").get(pk=pk)
            before = {"role": user.role.key, "is_active": user.is_active}
            serializer = UserSerializer(user, data=request.data, partial=True)
            serializer.is_valid(raise_exception=True)
            role = serializer.validated_data.get("role", user.role)
            active = serializer.validated_data.get("is_active", user.is_active)
            if user.id in admins and (role.key != Role.ADMINISTRATOR or not active):
                if user.id == request.user.id:
                    raise DomainError("You can't remove your own administrator access.", "self_lockout")
                if len(admins) == 1:
                    raise DomainError("The store needs at least one active administrator.", "last_administrator")
            serializer.save()
            after = {"role": role.key, "is_active": active}
            if after != before:
                audit(request, "user.update", user, {"email": user.email, "before": before, "after": after})
        return Response(UserSerializer(user).data)

    @extend_schema(request=InviteSerializer, responses={201: UserSerializer}, summary="Invite a staff member by email")
    def create(self, request):
        serializer = InviteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        user_id = supabase_admin.invite(data["email"], data["full_name"])
        with transaction.atomic():
            Profile.objects.filter(pk=user_id).update(role=data["role"])
            user = Profile.objects.select_related("role").get(pk=user_id)
            audit(request, "user.invite", user, {"email": user.email, "role": user.role.key})
        return Response(UserSerializer(user).data, status=status.HTTP_201_CREATED)


class RoleViewSet(viewsets.GenericViewSet):
    access = "staff.manage"
    serializer_class = RoleSerializer
    pagination_class = None

    def get_queryset(self):
        return Role.objects.prefetch_related("permissions").annotate(user_count=Count("profiles", distinct=True))

    @extend_schema(responses=RoleSerializer(many=True))
    def list(self, request):
        return Response(RoleSerializer(self.get_queryset(), many=True).data)

    @extend_schema(request=RoleSerializer, responses=RoleSerializer, summary="Set a role's permissions")
    def partial_update(self, request, pk=None):
        with transaction.atomic():
            role = Role.objects.select_for_update().get(pk=pk)
            if role.key == Role.ADMINISTRATOR or not role.is_staff:
                raise DomainError(f"{role.name} permissions are fixed.", "fixed_role")
            serializer = RoleSerializer(role, data=request.data, partial=True)
            serializer.is_valid(raise_exception=True)
            wanted = {p.key for p in serializer.validated_data.get("permissions", role.permissions.all())}
            current = set(role.permissions.values_list("key", flat=True))
            RolePermission.objects.filter(role=role, permission_id__in=current - wanted).delete()
            RolePermission.objects.bulk_create([RolePermission(role=role, permission_id=key) for key in wanted - current])
            if wanted != current:
                audit(request, "role.permissions", role, {"role": role.key, "added": sorted(wanted - current),
                                                          "removed": sorted(current - wanted)})
        return Response(RoleSerializer(self.get_queryset().get(pk=pk)).data)


class PermissionListView(APIView):
    access = "staff.manage"

    @extend_schema(responses=PermissionSerializer(many=True))
    def get(self, request):
        return Response(PermissionSerializer(Permission.objects.all(), many=True).data)


@extend_schema(parameters=[OpenApiParameter(n) for n in ("search", "action", "entity_type", "date_from", "date_to")])
class AuditLogViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    access = "audit.view"
    serializer_class = AuditLogSerializer
    queryset = AuditLog.objects.none()

    def get_queryset(self):
        rows, params = AuditLog.objects.all(), self.request.query_params
        if search := params.get("search", "").strip():
            rows = rows.filter(Q(actor_email__icontains=search) | Q(action__icontains=search) | Q(entity_id=search))
        if entity := params.get("entity_type"):
            rows = rows.filter(entity_type=entity)
        for name, lookup in (("date_from", "created_at__date__gte"), ("date_to", "created_at__date__lte")):
            if value := params.get(name):
                try:
                    day = parse_date(value)
                except ValueError:
                    day = None
                if not day:
                    raise ValidationError({name: ["Use the format YYYY-MM-DD."]})
                rows = rows.filter(**{lookup: day})
        return rows


class SettingViewSet(viewsets.GenericViewSet):
    access = "settings.manage"
    serializer_class = SettingSerializer
    queryset = SystemSetting.objects.all()
    lookup_field = "key"

    @extend_schema(responses=SettingSerializer(many=True))
    def list(self, request):
        return Response(SettingSerializer(self.get_queryset(), many=True).data)

    @extend_schema(request=SettingSerializer, responses=SettingSerializer)
    def partial_update(self, request, key=None):
        setting = SystemSetting.objects.get(key=key)
        before = setting.value
        serializer = SettingSerializer(setting, data=request.data)
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            serializer.save(updated_by_id=request.user.id)
            audit(request, "setting.update", setting, {"before": before, "after": setting.value})
        return Response(serializer.data)
