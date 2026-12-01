from django.core.management.base import BaseCommand, CommandError

from apps.content_studio.models import BATCH_FAILED
from apps.content_studio.registry import CONTENT_TYPES
from apps.content_studio.services.generation import GenerationDisabledError, generate_candidates


class Command(BaseCommand):
    help = "Erzeugt KI-Vorschläge für einen Content-Typ. Freigabe erfolgt im Content-Studio."

    def add_arguments(self, parser):
        parser.add_argument("--type", required=True, choices=sorted(CONTENT_TYPES))
        parser.add_argument("--count", type=int, default=5)
        parser.add_argument("--category", default="")
        parser.add_argument("--deck", default="")
        parser.add_argument("--mode", default="")
        parser.add_argument("--notes", default="")
        parser.add_argument("--allow-stage3", action="store_true")

    def handle(self, *args, **options):
        params = {
            key: options[key]
            for key in ("category", "mode", "notes", "allow_stage3")
            if options.get(key)
        }
        if options.get("deck"):
            params["deck_code"] = options["deck"]
        try:
            batch = generate_candidates(
                content_type=options["type"],
                count=options["count"],
                params=params,
                actor=None,
            )
        except GenerationDisabledError as exc:
            raise CommandError(str(exc)) from exc
        if batch.status == BATCH_FAILED:
            raise CommandError(batch.error_summary or "Keine Vorschläge erzeugt.")
        self.stdout.write(
            self.style.SUCCESS(
                f"Batch {batch.pk}: {batch.created_count} Vorschläge, "
                f"{batch.rejected_count} übersprungen."
            )
        )
