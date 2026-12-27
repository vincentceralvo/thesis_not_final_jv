from django.db import models

from common.db import ColumnDefault, TimeStamped, UUIDModel


class Transaction(TimeStamped):
    PAYMENT, REFUND = TYPES = ("payment", "refund")
    METHODS = ("cash", "bank_transfer", "e_wallet", "card_terminal", "other")

    transaction_number = models.TextField(db_default=ColumnDefault(), editable=False)
    order = models.ForeignKey("orders.Order", models.RESTRICT, related_name="transactions")
    transaction_type = models.TextField()
    original_amount = models.DecimalField(max_digits=12, decimal_places=2)
    amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)  # kept by the database
    payment_method = models.TextField()
    reference = models.CharField(max_length=120, default="", blank=True)
    paid_at = models.DateTimeField()
    recorded_by = models.ForeignKey("accounts.Profile", models.RESTRICT, related_name="+", db_column="recorded_by")
    idempotency_key = models.UUIDField(null=True)

    class Meta(TimeStamped.Meta):
        db_table = "transactions"
        ordering = ["-paid_at", "-created_at"]


class TransactionAdjustment(UUIDModel):
    transaction = models.ForeignKey(Transaction, models.RESTRICT, related_name="adjustments")
    previous_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)  # filled in by the database
    new_amount = models.DecimalField(max_digits=12, decimal_places=2)
    reason = models.TextField()
    adjusted_by = models.ForeignKey("accounts.Profile", models.RESTRICT, related_name="+", db_column="adjusted_by")
    created_at = models.DateTimeField(db_default=ColumnDefault(), editable=False)

    class Meta(UUIDModel.Meta):
        db_table = "transaction_adjustments"
        ordering = ["created_at"]
