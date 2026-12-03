from django.core.management.base import BaseCommand

from apps.waitlist.services import send_launch_emails


class Command(BaseCommand):
    help = "Sendet die Launch-Mail an bestätigte, noch nicht benachrichtigte Interessenten."

    def handle(self, *args, **options):
        result = send_launch_emails()
        self.stdout.write(
            self.style.SUCCESS(
                f"Versendet: {result['sent']} · Fehler: {result['failed']} · Offen: {result['remaining']}"
            )
        )
