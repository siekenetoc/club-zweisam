from django.conf import settings
from django.core.exceptions import ValidationError

from apps.content_studio.models import (
    BATCH_FAILED,
    BATCH_PARTIAL,
    BATCH_SUCCEEDED,
    DRAFT_PENDING,
    DRAFT_PUBLISHED,
    ContentBatch,
    ContentDraft,
)
from apps.content_studio.providers import AIProviderError, get_provider
from apps.content_studio.registry import get_adapter
from apps.core.audit import AuditEntry


class GenerationDisabledError(RuntimeError):
    pass


def _audit(action, *, actor, **metadata):
    return AuditEntry.objects.create(
        actor=actor,
        action=action,
        target_type="content_studio.batch",
        target_id=str(metadata.get("batch_id", "")),
        metadata=metadata,
    )


def _filter_prompt(params: dict) -> str:
    parts = []
    if params.get("category"):
        parts.append(f"Kategorie: {params['category']}")
    if params.get("deck_code"):
        parts.append(f"Deck: {params['deck_code']}")
    if params.get("mode"):
        parts.append(f"Modus: {params['mode']}")
    if params.get("notes"):
        parts.append(f"Redaktioneller Hinweis: {params['notes']}")
    if params.get("allow_stage3"):
        parts.append("Stufe 3 ist ausdrücklich erlaubt, aber nur zurückhaltend formulieren.")
    else:
        parts.append("Keine Stufe-3-Inhalte.")
    return "\n".join(parts)


def build_prompt(adapter, count: int, params: dict) -> tuple[str, str]:
    examples = adapter.examples(limit=10)
    avoid = adapter.examples(limit=30)
    system_prompt = (
        "Du unterstützt die Redaktion von Club Zweisam, einer privaten App für Paare. "
        "Schreibe auf Deutsch. Tonalität: warm, respektvoll, consent-orientiert, nicht "
        "klinisch, ohne Schuldzuweisung oder Druck. Keine Therapie-, Diagnose- oder "
        "Heilversprechen. Keine expliziten sexuellen Details. Jeder Vorschlag muss "
        "freiwillig, abbrechbar und grenzrespektierend formuliert sein.\n"
        f"Content-Typ: {adapter.label}\n"
        f"Zusätzliche Regeln: {adapter.instructions}\n"
        f'Antworte ausschließlich mit JSON in diesem Schema: {{"items": ['
        f"{adapter.schema_description}]}}\n"
        "Keine Markdown-Erklärungen, keine Einleitung."
    )
    user_prompt = (
        f"Erzeuge genau {count} neue, voneinander verschiedene Vorschläge.\n"
        f"{_filter_prompt(params)}\n"
        "Orientierung an bereits freigegebenen Inhalten (nicht kopieren):\n"
        + ("\n".join(f"- {example}" for example in examples) if examples else "- keine")
        + "\n\nVermeide diese bereits vorhandenen Texte:\n"
        + ("\n".join(f"- {text}" for text in avoid) if avoid else "- keine")
    )
    return system_prompt, user_prompt


def generate_candidates(*, content_type: str, count: int, params: dict, actor=None) -> ContentBatch:
    if not getattr(settings, "CONTENT_STUDIO_ENABLED", False):
        raise GenerationDisabledError("Content-Studio ist deaktiviert.")

    adapter = get_adapter(content_type)
    try:
        count = int(count)
    except (TypeError, ValueError) as exc:
        raise ValidationError("Anzahl muss eine Zahl sein.") from exc
    count = max(1, min(count, adapter.max_count))
    params = dict(params or {})
    params["count"] = count

    provider = get_provider()
    batch = ContentBatch.objects.create(
        content_type=adapter.key,
        module=adapter.module,
        status="running",
        requested_count=count,
        provider=getattr(provider, "name", ""),
        model_name=getattr(provider, "model_name", ""),
        prompt_version=adapter.prompt_version,
        params=params,
        created_by=actor,
    )

    system_prompt, user_prompt = build_prompt(adapter, count, params)
    try:
        data = provider.generate_json(system_prompt=system_prompt, user_prompt=user_prompt)
    except AIProviderError as exc:
        batch.status = BATCH_FAILED
        batch.error_summary = str(exc)[:500]
        batch.save(update_fields=["status", "error_summary", "updated_at"])
        _audit(
            "content.generate",
            actor=actor,
            batch_id=batch.pk,
            content_type=adapter.key,
            status=batch.status,
        )
        return batch

    items = data.get("items")
    if not isinstance(items, list):
        batch.status = BATCH_FAILED
        batch.error_summary = "Die KI-Antwort enthielt keine Liste 'items'."
        batch.save(update_fields=["status", "error_summary", "updated_at"])
        _audit(
            "content.generate",
            actor=actor,
            batch_id=batch.pk,
            content_type=adapter.key,
            status=batch.status,
        )
        return batch

    existing = adapter.all_normalized_texts()
    seen_keys = {
        draft.dedupe_key
        for draft in ContentDraft.objects.filter(
            content_type=adapter.key, status__in=[DRAFT_PENDING, DRAFT_PUBLISHED]
        )
    }
    created = 0
    rejected = 0
    for raw_item in items[:count]:
        try:
            payload = adapter.validate(raw_item, options=params)
            normalized = adapter.normalize(payload)
            if normalized in existing:
                rejected += 1
                continue
            dedupe_key = adapter.dedupe_key(payload)
            if dedupe_key in seen_keys:
                rejected += 1
                continue
            ContentDraft.objects.create(
                batch=batch,
                content_type=adapter.key,
                module=adapter.module,
                payload=payload,
                normalized_text=normalized,
                dedupe_key=dedupe_key,
                status=DRAFT_PENDING,
            )
        except ValidationError:
            rejected += 1
            continue
        existing.add(normalized)
        seen_keys.add(dedupe_key)
        created += 1

    if created and (rejected or created < count):
        status = BATCH_PARTIAL
    elif created:
        status = BATCH_SUCCEEDED
    else:
        status = BATCH_FAILED
    batch.created_count = created
    batch.rejected_count = rejected
    batch.status = status
    if not created:
        batch.error_summary = (
            "Keine gültigen neuen Vorschläge. Möglicherweise Duplikate oder ungültige Felder."
        )
    batch.save(
        update_fields=[
            "created_count",
            "rejected_count",
            "status",
            "error_summary",
            "updated_at",
        ]
    )
    _audit(
        "content.generate",
        actor=actor,
        batch_id=batch.pk,
        content_type=adapter.key,
        status=batch.status,
        created=created,
        rejected=rejected,
    )
    return batch
