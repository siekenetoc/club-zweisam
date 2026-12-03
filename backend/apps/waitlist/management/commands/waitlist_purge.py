from django.core.management.base import BaseCommand

from apps.waitlist.services import purge_pending_entries


class Command(BaseCommand):
    help = "Löscht unbestätigte Wartelisten-Einträge nach der Aufbewahrungsfrist."

    def handle(self, *args, **options):
        deleted = purge_pending_entries()
        self.stdout.write(self.style.SUCCESS(f"{deleted} unbestätigte Einträge gelöscht."))
