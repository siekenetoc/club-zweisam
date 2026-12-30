from django.core.management.base import BaseCommand, CommandError

from apps.pages.instagram import InstagramError, sync_instagram


class Command(BaseCommand):
    help = "Synchronisiert die letzten drei Instagram-Beiträge für die Startseite."

    def handle(self, *args, **options):
        try:
            result = sync_instagram()
        except InstagramError as exc:
            raise CommandError(str(exc)) from None

        if result.skipped:
            self.stdout.write(
                "Instagram-Sync übersprungen: Verbindung deaktiviert oder nicht konfiguriert."
            )
            return

        refreshed = " Token erneuert." if result.token_refreshed else ""
        self.stdout.write(
            self.style.SUCCESS(
                f"{result.processed} Instagram-Beiträge aktualisiert, "
                f"{result.removed} entfernt.{refreshed}"
            )
        )
