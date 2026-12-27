from rest_framework import serializers

from common import storage
from common.models import AuditLog, SystemSetting
from customers.models import ConsentRecord

from .models import Permission, Profile, Role


class RoleBriefSerializer(serializers.ModelSerializer):
    class Meta:
        model = Role
        fields = ["id", "key", "name", "is_staff"]


class MeSerializer(serializers.Serializer):
    id = serializers.UUIDField(read_only=True)
    email = serializers.EmailField(read_only=True)
    full_name = serializers.CharField(max_length=120, allow_blank=True)
    phone = serializers.RegexField(r"^[0-9+()\- ]{0,30}$", allow_blank=True,
                                   error_messages={"invalid": "Use only digits, spaces and + ( ) -."})
    address = serializers.CharField(max_length=500, allow_blank=True, source="customer.address", required=False)
    role = RoleBriefSerializer(read_only=True)
    avatar_url = serializers.SerializerMethodField()
    permissions = serializers.SerializerMethodField()
    created_at = serializers.DateTimeField(read_only=True)

    def get_avatar_url(self, profile) -> str | None:
        return storage.signed_url(storage.PROFILE_IMAGES, profile.avatar_path, 3600)

    def get_permissions(self, profile) -> list[str]:
        return sorted(self.context["request"].user.permissions)

    def update(self, profile, data):
        customer = data.pop("customer", None)
        for field, value in data.items():
            setattr(profile, field, value.strip())
        profile.save(update_fields=["full_name", "phone"])
        if customer and hasattr(profile, "customer"):
            profile.customer.address = customer["address"].strip()
            profile.customer.save(update_fields=["address"])
        return profile


class ConsentSerializer(serializers.ModelSerializer):
    purpose = serializers.ChoiceField(ConsentRecord.PURPOSES)

    class Meta:
        model = ConsentRecord
        fields = ["id", "purpose", "policy_version", "granted_at", "revoked_at"]
        read_only_fields = ["policy_version", "granted_at", "revoked_at"]


class PermissionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Permission
        fields = ["key", "description"]


class RoleSerializer(serializers.ModelSerializer):
    permissions = serializers.PrimaryKeyRelatedField(many=True, queryset=Permission.objects.all())
    user_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = Role
        fields = ["id", "key", "name", "description", "is_staff", "permissions", "user_count"]
        read_only_fields = ["key", "name", "description", "is_staff"]


class UserSerializer(serializers.ModelSerializer):
    role = RoleBriefSerializer(read_only=True)
    role_id = serializers.PrimaryKeyRelatedField(source="role", queryset=Role.objects.all(), write_only=True, required=False)

    class Meta:
        model = Profile
        fields = ["id", "email", "full_name", "phone", "role", "role_id", "is_active", "created_at"]
        read_only_fields = ["id", "email", "full_name", "phone", "created_at"]


class InviteSerializer(serializers.Serializer):
    email = serializers.EmailField()
    full_name = serializers.CharField(max_length=120)
    role_id = serializers.PrimaryKeyRelatedField(source="role", queryset=Role.objects.filter(is_staff=True))


class AuditLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = AuditLog
        fields = ["id", "actor_email", "action", "entity_type", "entity_id", "details", "ip_address", "created_at"]


class SettingSerializer(serializers.ModelSerializer):
    class Meta:
        model = SystemSetting
        fields = ["key", "value", "description", "updated_at"]
        read_only_fields = ["key", "description", "updated_at"]

    # Allowed values for each setting, so a typo can't break the store.
    RULES = {
        "store_name": serializers.CharField(max_length=80),
        "currency": serializers.RegexField(r"^[A-Z]{3}$", error_messages={"invalid": "Use a 3-letter code such as PHP."}),
        "pickup_address": serializers.CharField(max_length=300, allow_blank=True),
        "contact_email": serializers.EmailField(allow_blank=True),
        "low_stock_threshold": serializers.IntegerField(min_value=0, max_value=10000),
        "tryon_retention_days": serializers.IntegerField(min_value=1, max_value=365),
        "tryon_daily_limit": serializers.IntegerField(min_value=0, max_value=1000),
        "privacy_policy_version": serializers.CharField(max_length=20),
    }

    def validate_value(self, value):
        return self.RULES[self.instance.key].run_validation(value)
