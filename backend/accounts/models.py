from django.db import models

from common.db import TimeStamped


class Permission(models.Model):
    key = models.TextField(primary_key=True)
    description = models.TextField()

    class Meta:
        managed = False
        db_table = "permissions"
        ordering = ["key"]


class Role(TimeStamped):
    CUSTOMER = "customer"
    ADMINISTRATOR = "administrator"
    PRODUCTION_STAFF = "production_staff"

    key = models.TextField(unique=True)
    name = models.TextField()
    description = models.TextField(default="")
    is_staff = models.BooleanField(default=True)
    permissions = models.ManyToManyField(Permission, through="RolePermission")

    class Meta(TimeStamped.Meta):
        db_table = "roles"
        ordering = ["name"]


class RolePermission(models.Model):
    id = models.UUIDField(primary_key=True, db_default=models.Func(function="gen_random_uuid"), editable=False)
    role = models.ForeignKey(Role, models.CASCADE)
    permission = models.ForeignKey(Permission, models.CASCADE, db_column="permission_key")

    class Meta:
        managed = False
        db_table = "role_permissions"


class Profile(TimeStamped):
    id = models.UUIDField(primary_key=True)  # equals auth.users.id
    role = models.ForeignKey(Role, models.RESTRICT, related_name="profiles")
    email = models.EmailField()
    full_name = models.CharField(max_length=120, default="", blank=True)
    phone = models.CharField(max_length=30, default="", blank=True)
    avatar_path = models.TextField(null=True)
    is_active = models.BooleanField(default=True)

    class Meta(TimeStamped.Meta):
        db_table = "profiles"
        ordering = ["full_name", "email"]

    @property
    def display_name(self):
        return self.full_name or self.email
