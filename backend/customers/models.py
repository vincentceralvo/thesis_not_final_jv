from django.contrib.postgres.fields import ArrayField
from django.db import models

from common.api import DomainError
from common.db import TimeStamped, UUIDModel
from common.models import SystemSetting


class Customer(TimeStamped):
    profile = models.OneToOneField("accounts.Profile", models.CASCADE, related_name="customer")
    address = models.CharField(max_length=500, default="", blank=True)

    class Meta(TimeStamped.Meta):
        db_table = "customers"


class CustomerPreference(models.Model):
    customer = models.OneToOneField(Customer, models.CASCADE, primary_key=True, related_name="preference")
    preferred_size_ids = ArrayField(models.UUIDField(), default=list)
    undertone_override = models.TextField(null=True)

    class Meta:
        managed = False
        db_table = "customer_preferences"


class ConsentRecord(UUIDModel):
    PURPOSES = ("virtual_tryon", "skin_tone_analysis")

    customer = models.ForeignKey(Customer, models.CASCADE, related_name="consents")
    purpose = models.TextField()
    policy_version = models.TextField()
    granted_at = models.DateTimeField(db_default=models.functions.Now(), editable=False)
    revoked_at = models.DateTimeField(null=True)

    class Meta(UUIDModel.Meta):
        db_table = "consent_records"
        ordering = ["-granted_at"]

    @classmethod
    def require(cls, customer_id, purpose):
        """The customer's active consent to the current privacy policy, or a clear refusal."""
        consent = cls.objects.filter(customer_id=customer_id, purpose=purpose, revoked_at=None,
                                     policy_version=SystemSetting.get("privacy_policy_version")).first()
        if not consent:
            raise DomainError("Please agree to photo processing first.", "consent_required", 403)
        return consent
