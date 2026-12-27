from django.core.serializers.json import DjangoJSONEncoder
from django.db import models


class AuditLog(models.Model):
    id = models.BigAutoField(primary_key=True)
    actor = models.ForeignKey("accounts.Profile", models.SET_NULL, null=True, related_name="+")
    actor_email = models.TextField(default="")
    action = models.TextField()
    entity_type = models.TextField()
    entity_id = models.TextField(default="")
    details = models.JSONField(default=dict, encoder=DjangoJSONEncoder)
    ip_address = models.GenericIPAddressField(null=True)
    created_at = models.DateTimeField(db_default=models.functions.Now(), editable=False)

    class Meta:
        managed = False
        db_table = "audit_logs"
        ordering = ["-id"]


class SystemSetting(models.Model):
    key = models.TextField(primary_key=True)
    value = models.JSONField()
    description = models.TextField(default="")
    updated_by = models.ForeignKey("accounts.Profile", models.SET_NULL, null=True, related_name="+", db_column="updated_by")
    updated_at = models.DateTimeField(editable=False, db_default=models.functions.Now())

    class Meta:
        managed = False
        db_table = "system_settings"
        ordering = ["key"]

    @classmethod
    def get(cls, key):
        return cls.objects.values_list("value", flat=True).get(key=key)
