from django.apps import apps
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from apps.content_studio.models import (
    DRAFT_DUPLICATE,
    DRAFT_PENDING,
    DRAFT_PUBLISHED,
    DRAFT_REJECTED,
    ContentDraft,
)
from apps.content_studio.registry import get_adapter
from apps.core.audit import AuditEntry
from apps.core.permissions import is_platform_admin


def _audit(action, *, actor, draft: ContentDraft, **metadata):
    return AuditEntry.objects.create(
        actor=actor,
        action=action,
        target_type="content_studio.draft",
        target_id=str(draft.pk),
        metadata=metadata,
    )


def _require_platform_admin(actor):
    if not is_platform_admin(actor):
        raise PermissionDenied("Nur Plattform-Admins dürfen Inhalte freigeben.")


def approve_draft(*, draft: ContentDraft, actor, payload=None, allow_stage3=False) -> ContentDraft:
    _require_platform_admin(actor)
    adapter = get_adapter(draft.content_type)
    with transaction.atomic():
        draft = ContentDraft.objects.select_for_update().get(pk=draft.pk)
        if draft.status != DRAFT_PENDING:
            raise ValidationError("Dieser Vorschlag ist nicht mehr offen.")
        clean_payload = adapter.validate(
            payload if payload is not None else draft.payload,
            options={"allow_stage3": allow_stage3},
        )
        normalized = adapter.normalize(clean_payload)
        if normalized in adapter.all_normalized_texts():
            draft.status = DRAFT_DUPLICATE
            draft.review_note = "Bereits vorhandener Inhalt."
            draft.reviewed_by = actor
            draft.reviewed_at = timezone.now()
            draft.save(
                update_fields=["status", "review_note", "reviewed_by", "reviewed_at", "updated_at"]
            )
            _audit("content.duplicate", actor=actor, draft=draft, content_type=draft.content_type)
            return draft

        published = adapter.publish(clean_payload, actor=actor)
        draft.payload = clean_payload
        draft.normalized_text = normalized
        draft.dedupe_key = adapter.dedupe_key(clean_payload)
        draft.status = DRAFT_PUBLISHED
        draft.review_note = ""
        draft.reviewed_by = actor
        draft.reviewed_at = timezone.now()
        draft.published_model = adapter.target_label
        draft.published_object_id = published.pk
        draft.save(
            update_fields=[
                "payload",
                "normalized_text",
                "dedupe_key",
                "status",
                "review_note",
                "reviewed_by",
                "reviewed_at",
                "published_model",
                "published_object_id",
                "updated_at",
            ]
        )
        _audit(
            "content.publish",
            actor=actor,
            draft=draft,
            content_type=draft.content_type,
            published_model=adapter.target_label,
            published_object_id=published.pk,
        )
        return draft


def reject_draft(*, draft: ContentDraft, actor, note: str = "") -> ContentDraft:
    _require_platform_admin(actor)
    with transaction.atomic():
        draft = ContentDraft.objects.select_for_update().get(pk=draft.pk)
        if draft.status != DRAFT_PENDING:
            raise ValidationError("Dieser Vorschlag ist nicht mehr offen.")
        draft.status = DRAFT_REJECTED
        draft.review_note = (note or "").strip()
        draft.reviewed_by = actor
        draft.reviewed_at = timezone.now()
        draft.save(
            update_fields=["status", "review_note", "reviewed_by", "reviewed_at", "updated_at"]
        )
        _audit(
            "content.reject",
            actor=actor,
            draft=draft,
            content_type=draft.content_type,
        )
        return draft


def bulk_approve(*, drafts, actor, allow_stage3=False) -> tuple[int, list[str]]:
    approved = 0
    errors = []
    for draft in drafts:
        try:
            approve_draft(draft=draft, actor=actor, allow_stage3=allow_stage3)
        except (ValidationError, PermissionDenied) as exc:
            errors.append(f"{draft.pk}: {getattr(exc, 'message', str(exc))}")
        else:
            approved += 1
    return approved, errors


def bulk_reject(*, drafts, actor, note: str = "") -> tuple[int, list[str]]:
    rejected = 0
    errors = []
    for draft in drafts:
        try:
            reject_draft(draft=draft, actor=actor, note=note)
        except (ValidationError, PermissionDenied) as exc:
            errors.append(f"{draft.pk}: {getattr(exc, 'message', str(exc))}")
        else:
            rejected += 1
    return rejected, errors


def deactivate_published(*, draft: ContentDraft, actor) -> ContentDraft:
    _require_platform_admin(actor)
    if draft.status != DRAFT_PUBLISHED or not draft.published_model:
        raise ValidationError("Nur freigegebene Inhalte können deaktiviert werden.")
    model = apps.get_model(draft.published_model)
    obj = model.objects.filter(pk=draft.published_object_id).first()
    if obj is None:
        raise ValidationError("Der veröffentlichte Inhalt wurde nicht gefunden.")
    if hasattr(obj, "is_active"):
        obj.is_active = False
        obj.save(
            update_fields=(
                ["is_active", "updated_at"] if hasattr(obj, "updated_at") else ["is_active"]
            )
        )
    _audit(
        "content.deactivate",
        actor=actor,
        draft=draft,
        content_type=draft.content_type,
        published_model=draft.published_model,
        published_object_id=draft.published_object_id,
    )
    return draft
