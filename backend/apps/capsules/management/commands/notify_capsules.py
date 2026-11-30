from django.core.management.base import BaseCommand

from apps.capsules.services import notify_due_capsules


class Command(BaseCommand):
    help = "Versendet fällige Zeitkapsel-Benachrichtigungen."

    def handle(self, *args, **options):
        count = notify_due_capsules()
        self.stdout.write(self.style.SUCCESS(f"{count} Zeitkapsel-Benachrichtigung(en) erzeugt."))
