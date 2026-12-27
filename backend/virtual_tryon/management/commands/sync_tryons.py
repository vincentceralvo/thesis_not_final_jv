from django.core.management.base import BaseCommand

from virtual_tryon.models import TryOnSession
from virtual_tryon.services import delete_expired, sync


class Command(BaseCommand):
    help = "Finish try-ons that were waiting when the API restarted, and delete expired photos. Safe to run at any time."

    def handle(self, **options):
        for session in TryOnSession.objects.filter(status__in=TryOnSession.ACTIVE):
            self.stdout.write(f"{session.id}: {sync(session).status}")
        self.stdout.write(f"{delete_expired(1000)} expired try-ons deleted")
