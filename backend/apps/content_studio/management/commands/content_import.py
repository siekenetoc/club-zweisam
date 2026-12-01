import json
from pathlib import Path

from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import IntegrityError

from apps.accounts.models import User
from apps.content_studio.models import (
    BATCH_FAILED,
    BATCH_PARTIAL,
    BATCH_RUNNING,
    BATCH_SUCCEEDED,
    DRAFT_PENDING,
    DRAFT_PUBLISHED,
    ContentBatch,
    ContentDraft,
)
from apps.content_studio.registry import get_adapter
from apps.content_studio.services.publishing import approve_draft
from apps.core.audit import AuditEntry

DEFAULT_PATH = Path(__file__).resolve().parents[2] / "data" / "content_pack_v1.json"


class Command(BaseCommand):
    help = "Importiert ein kuratiertes Content-Paket als Drafts und optional direkt zur Freigabe."

    def add_arguments(self, parser):
        parser.add_argument("--path", default=str(DEFAULT_PATH))
        parser.add_argument("--actor-username")
        parser.add_argument("--approve", action="store_true")
        parser.add_argument("--allow-stage3", action="store_true")

    def handle(self, *args, **options):
        path = Path(options["path"])
        if not path.is_file():
            raise CommandError(f"Content-Paket nicht gefunden: {path}")
        data = json.loads(path.read_text(encoding="utf-8"))
        packs = data.get("packs", data)
        if not isinstance(packs, dict):
            raise CommandError("Das Paket muss ein Objekt mit 'packs' enthalten.")

        actor = None
        if options.get("actor_username"):
            actor = User.objects.filter(username=options["actor_username"]).first()
            if actor is None:
                raise CommandError("Actor nicht gefunden.")
        if options["approve"] and actor is None:
            raise CommandError("--approve benötigt --actor-username eines Plattform-Admins.")

        for content_type, items in packs.items():
            get_adapter(content_type)
            if not isinstance(items, list):
                raise CommandError(f"{content_type}: items muss eine Liste sein.")
            batch = ContentBatch.objects.create(
                content_type=content_type,
                module=get_adapter(content_type).module,
                status=BATCH_RUNNING,
                requested_count=len(items),
                provider="manual_import",
                model_name="curated_pack",
                prompt_version="manual-v1",
                params={"source": path.name},
                created_by=actor,
            )
            adapter = get_adapter(content_type)
            existing = adapter.all_normalized_texts()
            seen_keys = {
                draft.dedupe_key
                for draft in ContentDraft.objects.filter(
                    content_type=content_type,
                    status__in=[DRAFT_PENDING, DRAFT_PUBLISHED],
                )
            }
            created = 0
            rejected = 0
            approved = 0
            errors = []
            for index, raw_item in enumerate(items, start=1):
                try:
                    payload = adapter.validate(
                        raw_item, options={"allow_stage3": options["allow_stage3"]}
                    )
                    normalized = adapter.normalize(payload)
                    if normalized in existing:
                        rejected += 1
                        continue
                    dedupe_key = adapter.dedupe_key(payload)
                    if dedupe_key in seen_keys:
                        rejected += 1
                        continue
                    draft = ContentDraft.objects.create(
                        batch=batch,
                        content_type=content_type,
                        module=adapter.module,
                        payload=payload,
                        normalized_text=normalized,
                        dedupe_key=dedupe_key,
                        status=DRAFT_PENDING,
                    )
                except (ValidationError, IntegrityError) as exc:
                    rejected += 1
                    errors.append(f"{content_type}[{index}]: {exc}")
                    continue
                existing.add(normalized)
                seen_keys.add(dedupe_key)
                created += 1
                if options["approve"]:
                    try:
                        approve_draft(
                            draft=draft,
                            actor=actor,
                            allow_stage3=options["allow_stage3"],
                        )
                    except (ValidationError, IntegrityError) as exc:
                        errors.append(f"{content_type}[{index}] Freigabe: {exc}")
                        continue
                    approved += 1

            if created and (rejected or errors or (options["approve"] and approved < created)):
                batch.status = BATCH_PARTIAL
            elif created:
                batch.status = BATCH_SUCCEEDED
            else:
                batch.status = BATCH_FAILED
            batch.created_count = created
            batch.rejected_count = rejected
            batch.error_summary = "\n".join(errors)[:2000]
            batch.save(
                update_fields=[
                    "status",
                    "created_count",
                    "rejected_count",
                    "error_summary",
                    "updated_at",
                ]
            )
            AuditEntry.objects.create(
                actor=actor,
                action="content.import",
                target_type="content_studio.batch",
                target_id=str(batch.pk),
                metadata={
                    "content_type": content_type,
                    "created": created,
                    "rejected": rejected,
                    "approved": approved,
                    "source": path.name,
                },
            )
            self.stdout.write(
                f"{content_type}: {created} Drafts, {approved} freigegeben, "
                f"{rejected} übersprungen."
            )
