from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from accounts.models import Profile, Role
from common.models import AuditLog


class Command(BaseCommand):
    help = "Give an existing, registered account the Administrator role. Use it once, for the first administrator."

    def add_arguments(self, parser):
        parser.add_argument("email")

    @transaction.atomic
    def handle(self, email, **options):
        profile = Profile.objects.filter(email__iexact=email).first()
        if not profile:
            raise CommandError(f"No account uses {email}. Register it on the website first.")
        profile.role = Role.objects.get(key=Role.ADMINISTRATOR)
        profile.save(update_fields=["role"])
        AuditLog.objects.create(actor_email="command line", action="user.make_admin", entity_type="profiles",
                                entity_id=str(profile.id), details={"email": profile.email})
        self.stdout.write(self.style.SUCCESS(f"{profile.email} is now an administrator."))
