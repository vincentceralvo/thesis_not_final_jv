from contextlib import contextmanager

from django.db import connection, models, transaction


class UUIDModel(models.Model):
    """Base for tables defined in supabase/migrations. PostgreSQL generates the id."""

    id = models.UUIDField(primary_key=True, db_default=models.Func(function="gen_random_uuid"), editable=False)

    class Meta:
        abstract = True
        managed = False


class TimeStamped(UUIDModel):
    created_at = models.DateTimeField(db_default=models.functions.Now(), editable=False)
    updated_at = models.DateTimeField(db_default=models.functions.Now(), editable=False)

    class Meta(UUIDModel.Meta):
        abstract = True


@contextmanager
def acting(user, note=""):
    """A transaction in which the database's order-history trigger knows who acts and why."""
    with transaction.atomic():
        with connection.cursor() as cursor:
            cursor.execute(
                "select set_config('app.actor_id', %s, true), set_config('app.status_note', %s, true)",
                [str(user.id) if user else "", note or ""],
            )
        yield
