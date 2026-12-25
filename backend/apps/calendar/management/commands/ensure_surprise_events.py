from django.core.management.base import BaseCommand

from apps.calendar.surprises import ensure_all_surprise_events, upcoming_content_gaps


class Command(BaseCommand):
    help = "Plant und startet fällige Überraschungs-Events und versendet neutrale Hinweise."

    def handle(self, *args, **options):
        result = ensure_all_surprise_events()
        self.stdout.write(
            self.style.SUCCESS(f"{result['created']} Überraschungs-Event(s) gestartet.")
        )
        for gap in result["gaps"]:
            self.stdout.write(
                self.style.WARNING(
                    f"Inhaltslücke: {gap['clubroom_name']} · {gap['kind_label']} · "
                    f"{gap['theme_label'] or 'ohne Thema'} · "
                    f"{gap['available']}/{gap['needed']} Aufgaben verfügbar."
                )
            )
        for gap in upcoming_content_gaps():
            self.stdout.write(
                self.style.WARNING(
                    f"Bevorstehende Inhaltslücke: {gap['clubroom_name']} · "
                    f"{gap['kind_label']} · {gap['theme_label'] or 'ohne Thema'} · "
                    f"{gap['available']}/{gap['needed']} Aufgaben verfügbar."
                )
            )
