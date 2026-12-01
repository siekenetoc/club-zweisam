import hashlib
from datetime import timedelta

from django.conf import settings
from django.db.models import Max
from django.utils import timezone

from apps.content_studio.models import ContentUsage
from apps.content_studio.registry import get_adapter


def _usage_state(clubroom, content_type):
    rows = (
        ContentUsage.objects.filter(clubroom=clubroom, content_type=content_type)
        .values("object_id")
        .annotate(last_used=Max("used_at"))
    )
    return {row["object_id"]: row["last_used"] for row in rows}


def _sort_key(obj, *, clubroom, content_type, seed, last_used, recent_ids):
    last = last_used.get(obj.pk)
    digest = hashlib.sha256(f"{seed}:{clubroom.pk}:{content_type}:{obj.pk}".encode()).hexdigest()
    return (
        1 if obj.pk in recent_ids else 0,
        last.timestamp() if last else 0,
        digest,
    )


def ordered_for_clubroom(
    clubroom,
    content_type: str,
    *,
    filters=None,
    seed: str = "",
) -> list:
    adapter = get_adapter(content_type)
    queryset = adapter.active_queryset()
    queryset = adapter.filter_queryset(queryset, filters)
    objects = list(queryset)
    if not objects:
        return []
    if not getattr(settings, "CONTENT_ROTATION_ENABLED", True):
        return objects

    last_used = _usage_state(clubroom, content_type)
    cooldown_days = int(getattr(settings, "CONTENT_ROTATION_COOLDOWN_DAYS", 90))
    cutoff = timezone.now() - timedelta(days=cooldown_days)
    recent_ids = {object_id for object_id, last in last_used.items() if last >= cutoff}
    return sorted(
        objects,
        key=lambda obj: _sort_key(
            obj,
            clubroom=clubroom,
            content_type=content_type,
            seed=seed,
            last_used=last_used,
            recent_ids=recent_ids,
        ),
    )


def record_usage(
    *,
    clubroom,
    content_type: str,
    objects,
    period_key: str | None = None,
    context: str = "",
) -> None:
    objects = [obj for obj in objects if obj is not None]
    if not objects:
        return
    if period_key:
        ContentUsage.objects.update_or_create(
            clubroom=clubroom,
            content_type=content_type,
            period_key=period_key,
            defaults={
                "object_id": objects[0].pk,
                "used_at": timezone.now(),
                "context": context,
            },
        )
        return
    for obj in objects:
        ContentUsage.objects.create(
            clubroom=clubroom,
            content_type=content_type,
            object_id=obj.pk,
            context=context,
        )


def pick_for_clubroom(
    clubroom,
    content_type: str,
    *,
    limit: int = 1,
    period_key: str | None = None,
    filters=None,
    seed: str = "",
    context: str = "",
    record: bool = True,
) -> list:
    adapter = get_adapter(content_type)
    if period_key:
        usage = ContentUsage.objects.filter(
            clubroom=clubroom,
            content_type=content_type,
            period_key=period_key,
        ).first()
        if usage is not None:
            queryset = adapter.filter_queryset(adapter.active_queryset(), filters)
            existing = next((obj for obj in queryset if obj.pk == usage.object_id), None)
            if existing is not None:
                return [existing]

    ordered = ordered_for_clubroom(clubroom, content_type, filters=filters, seed=seed)
    selected = ordered[: max(0, int(limit))]
    if record and selected:
        record_usage(
            clubroom=clubroom,
            content_type=content_type,
            objects=selected,
            period_key=period_key,
            context=context,
        )
    return selected
