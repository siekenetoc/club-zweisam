import hashlib
from datetime import date, timedelta

from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.urls import reverse
from django.utils import timezone

from apps.calendar.models import (
    KIND_ADVENT,
    KIND_CHOICES,
    KIND_THEME_WEEK,
    KIND_WEEKEND,
    PROMPT_CATEGORY_KEYS,
    PROMPT_CATEGORY_LABELS,
    STATUS_ACTIVE,
    STATUS_CANCELLED,
    STATUS_COMPLETED,
    THEME_KEYS,
    THEME_LABELS,
    SurpriseDoor,
    SurpriseEvent,
    SurprisePause,
    SurprisePrompt,
)
from apps.clubroom.models import Clubroom, Membership
from apps.clubroom.permissions import OWNER
from apps.core.live import fingerprint

SURPRISE_PROMPT_CONTENT_TYPE = "calendar.surprise_prompt"
GRACE_SETTING_BY_KIND = {
    KIND_ADVENT: ("SURPRISE_GRACE_DAYS_ADVENT", 3),
    KIND_WEEKEND: ("SURPRISE_GRACE_DAYS_WEEKEND", 1),
    KIND_THEME_WEEK: ("SURPRISE_GRACE_DAYS_THEME_WEEK", 1),
}


def _owner_ids(clubroom):
    return list(
        Membership.objects.filter(
            clubroom=clubroom,
            revoked_at__isnull=True,
            role=OWNER,
        ).values_list("user_id", flat=True)
    )


def surprise_state(clubroom):
    owner_ids = _owner_ids(clubroom)
    paused_user_ids = list(
        SurprisePause.objects.filter(
            clubroom=clubroom,
            user_id__in=owner_ids,
        ).values_list("user_id", flat=True)
    )
    ready = len(owner_ids) >= 2 and not paused_user_ids
    return {
        "owner_ids": owner_ids,
        "paused_user_ids": paused_user_ids,
        "ready": ready,
        "is_paused": bool(paused_user_ids) or len(owner_ids) < 2,
    }


def _actor_can_pause(clubroom, user):
    return Membership.objects.filter(
        clubroom=clubroom,
        user=user,
        revoked_at__isnull=True,
        role=OWNER,
    ).exists()


def toggle_surprise_pause(*, clubroom, user, enabled=None):
    if not _actor_can_pause(clubroom, user):
        raise ValueError("Nur Hauptmitglieder können Überraschungen pausieren.")
    existing = SurprisePause.objects.filter(clubroom=clubroom, user=user).exists()
    target = (not existing) if enabled is None else bool(enabled)
    if target:
        SurprisePause.objects.get_or_create(clubroom=clubroom, user=user)
        _cancel_active_events(clubroom)
    else:
        SurprisePause.objects.filter(clubroom=clubroom, user=user).delete()
    return target


def _cancel_active_events(clubroom):
    now = timezone.now()
    SurpriseEvent.objects.filter(clubroom=clubroom, status=STATUS_ACTIVE).update(
        status=STATUS_CANCELLED,
        updated_at=now,
    )


def _digest(*parts):
    return hashlib.sha256(":".join(str(part) for part in parts).encode()).hexdigest()


def _deterministic_pick(seed, values):
    if not values:
        return None
    index = int(_digest(seed), 16) % len(values)
    return values[index]


def _used_prompt_state(clubroom):
    from apps.content_studio.models import ContentUsage

    used_ids = set(
        ContentUsage.objects.filter(
            clubroom=clubroom,
            content_type=SURPRISE_PROMPT_CONTENT_TYPE,
        ).values_list("object_id", flat=True)
    )
    used_families = set()
    if used_ids:
        used_families = set(
            SurprisePrompt.objects.filter(pk__in=used_ids).values_list("family_key", flat=True)
        )
    return used_ids, used_families


def select_prompts(
    *,
    clubroom,
    count,
    seed,
    category="",
    themes=None,
    balance_categories=False,
):
    used_ids, used_families = _used_prompt_state(clubroom)
    theme_set = set(themes or [])
    prompts = [
        prompt
        for prompt in SurprisePrompt.objects.filter(is_active=True)
        if prompt.pk not in used_ids
        and (not category or prompt.category == category)
        and (not theme_set or theme_set.intersection(prompt.themes or []))
    ]
    if not prompts:
        return []

    def hash_key(value):
        return _digest(clubroom.pk, seed, value)

    def family_sort_key(family_key):
        return (
            1 if family_key in used_families else 0,
            hash_key(f"family:{family_key}"),
        )

    by_family = {}
    for prompt in prompts:
        by_family.setdefault(prompt.family_key, []).append(prompt)

    families = list(by_family)
    families.sort(key=family_sort_key)
    if balance_categories:
        by_category = {}
        for family_key in families:
            category_key = by_family[family_key][0].category
            by_category.setdefault(category_key, []).append(family_key)
        family_order = []
        category_order = sorted(
            by_category,
            key=lambda value: (
                PROMPT_CATEGORY_KEYS.index(value) if value in PROMPT_CATEGORY_KEYS else 99,
                hash_key(f"category:{value}"),
            ),
        )
        while any(by_category.values()):
            for category_key in category_order:
                bucket = by_category.get(category_key) or []
                if bucket:
                    family_order.append(bucket.pop(0))
        families = family_order

    selected = []
    selected_ids = set()
    for family_key in families:
        if len(selected) >= count:
            break
        family_prompts = sorted(
            by_family[family_key],
            key=lambda prompt: hash_key(f"prompt:{prompt.pk}"),
        )
        prompt = family_prompts[0]
        selected.append(prompt)
        selected_ids.add(prompt.pk)

    if len(selected) < count:
        remaining = sorted(
            [prompt for prompt in prompts if prompt.pk not in selected_ids],
            key=lambda prompt: (
                family_sort_key(prompt.family_key),
                hash_key(f"prompt:{prompt.pk}"),
            ),
        )
        for prompt in remaining:
            if len(selected) >= count:
                break
            selected.append(prompt)
            selected_ids.add(prompt.pk)

    return selected


def record_prompt_usage(clubroom, prompts, context):
    from apps.content_studio.models import ContentUsage

    ContentUsage.objects.bulk_create(
        [
            ContentUsage(
                clubroom=clubroom,
                content_type=SURPRISE_PROMPT_CONTENT_TYPE,
                object_id=prompt.pk,
                context=context,
            )
            for prompt in prompts
        ]
    )


def grace_days_for_kind(kind):
    setting_name, default = GRACE_SETTING_BY_KIND.get(kind, (None, 0))
    value = getattr(settings, setting_name, default) if setting_name else default
    return max(0, int(value))


def history_events_for_clubroom(clubroom, today=None, limit=12):
    today = today or timezone.localdate()
    visibility = Q()
    for kind in GRACE_SETTING_BY_KIND:
        cutoff = today - timedelta(days=grace_days_for_kind(kind))
        visibility |= Q(kind=kind, end_date__gte=cutoff)
    return list(
        SurpriseEvent.objects.filter(clubroom=clubroom, status=STATUS_COMPLETED)
        .filter(visibility)
        .prefetch_related("doors")
        .order_by("-start_date", "-id")[:limit]
    )


def weekend_category_for(clubroom, saturday):
    return _deterministic_pick(
        f"weekend-category:{clubroom.pk}:{saturday.isoformat()}",
        PROMPT_CATEGORY_KEYS,
    )


def theme_week_theme_for(clubroom, year, month):
    return _deterministic_pick(
        f"theme-week-theme:{clubroom.pk}:{year}-{month}",
        THEME_KEYS,
    )


def theme_week_start_for(clubroom, year, month):
    if month == 12:
        return None
    first = date(year, month, 1)
    days_until_monday = (7 - first.weekday()) % 7
    mondays = []
    candidate = first + timedelta(days=days_until_monday)
    while candidate.month == month:
        if (candidate + timedelta(days=6)).month == month:
            mondays.append(candidate)
        candidate += timedelta(days=7)
    return _deterministic_pick(f"theme-week-start:{clubroom.pk}:{year}-{month}", mondays)


def weekend_saturday_for(today):
    if today.weekday() in (5, 6):
        return today - timedelta(days=today.weekday() - 5)
    return None


def chosen_theme_week_start(clubroom, today):
    if today.month == 12:
        return None
    chosen_start = theme_week_start_for(clubroom, today.year, today.month)
    if chosen_start is None:
        return None
    if chosen_start <= today <= chosen_start + timedelta(days=6):
        return chosen_start
    return None


def due_event_spec(clubroom, today):
    if today.month == 12 and 1 <= today.day <= 24:
        start_date = date(today.year, 12, 1)
        return {
            "kind": KIND_ADVENT,
            "theme": "",
            "title": "Gemeinsam durch den Advent",
            "start_date": start_date,
            "end_date": date(today.year, 12, 24),
            "count": 24,
            "seed": f"advent:{start_date.isoformat()}",
            "category": "",
            "themes": None,
            "balance_categories": True,
            "theme_label": "Adventszeit",
        }

    chosen_start = chosen_theme_week_start(clubroom, today)
    if chosen_start is not None:
        theme = theme_week_theme_for(clubroom, chosen_start.year, chosen_start.month)
        return {
            "kind": KIND_THEME_WEEK,
            "theme": theme,
            "title": THEME_LABELS[theme],
            "start_date": chosen_start,
            "end_date": chosen_start + timedelta(days=6),
            "count": 7,
            "seed": f"theme-week:{chosen_start.isoformat()}",
            "category": "",
            "themes": [theme],
            "balance_categories": False,
            "theme_label": THEME_LABELS[theme],
        }

    saturday = weekend_saturday_for(today)
    if saturday is not None:
        category = weekend_category_for(clubroom, saturday)
        return {
            "kind": KIND_WEEKEND,
            "theme": category,
            "title": f"Wochenend-Überraschung: {PROMPT_CATEGORY_LABELS[category]}",
            "start_date": saturday,
            "end_date": saturday + timedelta(days=1),
            "count": 2,
            "seed": f"weekend:{saturday.isoformat()}",
            "category": category,
            "themes": None,
            "balance_categories": False,
            "theme_label": PROMPT_CATEGORY_LABELS[category],
        }
    return None


def _event_exists(clubroom, spec):
    return SurpriseEvent.objects.filter(
        clubroom=clubroom,
        kind=spec["kind"],
        start_date=spec["start_date"],
    ).exists()


def _advent_event_for(clubroom, start_date):
    events = list(
        SurpriseEvent.objects.filter(
            clubroom=clubroom,
            kind=KIND_ADVENT,
            start_date=start_date,
        ).prefetch_related("doors")
    )
    if not events:
        return None

    def sort_key(event):
        opened = sum(1 for door in event.doors.all() if door.opened_at is not None)
        return (
            1 if event.status == STATUS_ACTIVE else 0,
            0 if not event.is_system else 1,
            opened,
            event.pk,
        )

    return max(events, key=sort_key)


def _prompts_for_spec(clubroom, spec):
    return select_prompts(
        clubroom=clubroom,
        count=spec["count"],
        seed=spec["seed"],
        category=spec.get("category", ""),
        themes=spec.get("themes"),
        balance_categories=spec.get("balance_categories", False),
    )


def _create_event_from_spec(clubroom, spec, prompts):
    event = SurpriseEvent.objects.create(
        clubroom=clubroom,
        kind=spec["kind"],
        theme=spec["theme"],
        title=spec["title"],
        start_date=spec["start_date"],
        end_date=spec["end_date"],
        status=STATUS_ACTIVE,
        is_system=True,
        created_by=None,
    )
    SurpriseDoor.objects.bulk_create(
        [
            SurpriseDoor(
                event=event,
                day=day,
                title=prompt.title,
                content=prompt.text,
                category=prompt.category,
                prompt_family=prompt.family_key,
                source_prompt=prompt,
            )
            for day, prompt in enumerate(prompts, start=1)
        ]
    )
    record_prompt_usage(clubroom, prompts, spec["kind"])
    return event


def _gap_payload(clubroom, spec, available):
    return {
        "clubroom": clubroom,
        "clubroom_name": clubroom.name,
        "kind": spec["kind"],
        "kind_label": dict(KIND_CHOICES).get(spec["kind"], spec["kind"]),
        "theme": spec["theme"],
        "theme_label": spec.get("theme_label", ""),
        "needed": spec["count"],
        "available": available,
    }


def notify_open_doors(clubroom, today=None):
    today = today or timezone.localdate()
    state = surprise_state(clubroom)
    if not state["ready"]:
        return 0
    event = SurpriseEvent.objects.filter(clubroom=clubroom, status=STATUS_ACTIVE).first()
    if event is None:
        return 0
    from apps.feed.models import EVENT_SURPRISE_READY
    from apps.feed.services import record_event

    sent = 0
    doors = event.doors.filter(
        opened_at__isnull=True,
        skipped_at__isnull=True,
        notified_at__isnull=True,
    ).order_by("day")
    for door in doors:
        if door.available_on != today:
            continue
        door.notified_at = timezone.now()
        door.save(update_fields=["notified_at", "updated_at"])
        record_event(
            clubroom=clubroom,
            event_type=EVENT_SURPRISE_READY,
            actor=None,
            metadata={},
            notify_user_ids=state["owner_ids"],
            link_path=reverse("calendar:surprises"),
        )
        sent += 1
    return sent


def _start_due_event(clubroom, spec, today):
    if spec["kind"] == KIND_ADVENT:
        existing = _advent_event_for(clubroom, spec["start_date"])
        if existing is not None:
            if (
                existing.status == STATUS_COMPLETED
                and not existing.is_system
                and existing.end_date >= today
            ):
                existing.status = STATUS_ACTIVE
                existing.updated_at = timezone.now()
                existing.save(update_fields=["status", "updated_at"])
                return existing, None
            return None, None
    if _event_exists(clubroom, spec):
        return None, None
    prompts = _prompts_for_spec(clubroom, spec)
    if len(prompts) >= spec["count"]:
        return _create_event_from_spec(clubroom, spec, prompts[: spec["count"]]), None
    return None, _gap_payload(clubroom, spec, len(prompts))


def ensure_events_for_clubroom(clubroom, today=None):
    today = today or timezone.localdate()
    created = None
    gap = None
    with transaction.atomic():
        clubroom = Clubroom.objects.select_for_update().get(pk=clubroom.pk)
        now = timezone.now()
        SurpriseEvent.objects.filter(
            clubroom=clubroom,
            status=STATUS_ACTIVE,
            end_date__lt=today,
        ).update(status=STATUS_COMPLETED, updated_at=now)
        state = surprise_state(clubroom)
        if not state["ready"]:
            _cancel_active_events(clubroom)
        elif not SurpriseEvent.objects.filter(clubroom=clubroom, status=STATUS_ACTIVE).exists():
            spec = due_event_spec(clubroom, today)
            if spec is not None:
                created, gap = _start_due_event(clubroom, spec, today)
        notify_open_doors(clubroom, today)
    return {"created": created, "gap": gap}


def ensure_all_surprise_events(today=None):
    today = today or timezone.localdate()
    created = 0
    gaps = []
    for clubroom in Clubroom.objects.filter(deleted_at__isnull=True).order_by("id"):
        result = ensure_events_for_clubroom(clubroom, today=today)
        if result["created"] is not None:
            created += 1
        if result["gap"] is not None:
            gaps.append(result["gap"])
    return {"created": created, "gaps": gaps}


def content_gaps(today=None):
    today = today or timezone.localdate()
    gaps = []
    for clubroom in Clubroom.objects.filter(deleted_at__isnull=True).order_by("id"):
        state = surprise_state(clubroom)
        if not state["ready"]:
            continue
        if SurpriseEvent.objects.filter(clubroom=clubroom, status=STATUS_ACTIVE).exists():
            continue
        spec = due_event_spec(clubroom, today)
        if spec is None or _event_exists(clubroom, spec):
            continue
        prompts = _prompts_for_spec(clubroom, spec)
        if len(prompts) < spec["count"]:
            gaps.append(_gap_payload(clubroom, spec, len(prompts)))
    return gaps


def _preview_available(clubroom, spec):
    start_date = spec["start_date"]
    if spec["kind"] == KIND_ADVENT:
        existing = _advent_event_for(clubroom, start_date)
        if existing is not None:
            return existing.status != STATUS_CANCELLED and existing.end_date >= start_date
    elif _event_exists(clubroom, spec):
        return False
    prompts = _prompts_for_spec(clubroom, spec)
    return len(prompts) >= spec["count"]


def lounge_announcement_state(clubroom, user, today=None):
    today = today or timezone.localdate()
    if not surprise_state(clubroom)["ready"]:
        return None
    url = reverse("calendar:surprises")
    event = (
        SurpriseEvent.objects.filter(clubroom=clubroom, status=STATUS_ACTIVE)
        .prefetch_related("doors")
        .first()
    )
    if event is not None:
        doors = list(event.doors.all())
        pending = next(
            (
                door
                for door in doors
                if door.opened_at is None and door.skipped_at is None and door.available_on <= today
            ),
            None,
        )
        base = {
            "kind": event.kind,
            "kind_label": event.get_kind_display(),
            "url": url,
            "end_date": event.end_date,
        }
        if pending is not None:
            return {**base, "state": "pending", "door_day": pending.day}
        next_door = next(
            (
                door
                for door in doors
                if door.opened_at is None and door.skipped_at is None and door.available_on > today
            ),
            None,
        )
        return {
            **base,
            "state": "running",
            "next_date": next_door.available_on if next_door is not None else None,
            "next_is_tomorrow": bool(
                next_door is not None and next_door.available_on == today + timedelta(days=1)
            ),
        }

    tomorrow = today + timedelta(days=1)
    spec = due_event_spec(clubroom, tomorrow)
    if spec is not None and spec["start_date"] == tomorrow and _preview_available(clubroom, spec):
        return {
            "state": "preview",
            "kind": spec["kind"],
            "kind_label": dict(KIND_CHOICES).get(spec["kind"], spec["kind"]),
            "starts_on": tomorrow,
            "url": url,
        }
    return None


def lounge_announcement_context(clubroom, user, today=None):
    today = today or timezone.localdate()
    announcement = lounge_announcement_state(clubroom, user, today)
    extra_parts = [
        f"user:{user.pk}",
        f"day:{today.isoformat()}",
        f"state:{announcement['state'] if announcement else 'none'}",
    ]
    if announcement:
        for key in ("kind", "door_day", "next_date", "next_is_tomorrow", "end_date"):
            extra_parts.append(f"{key}:{announcement.get(key)}")
    version = fingerprint(
        SurpriseEvent.objects.filter(clubroom=clubroom, status=STATUS_ACTIVE),
        SurpriseDoor.objects.filter(
            event__clubroom=clubroom,
            event__status=STATUS_ACTIVE,
        ),
        SurprisePause.objects.filter(clubroom=clubroom),
        extra=":".join(extra_parts),
    )
    return announcement, version


def upcoming_content_gaps(today=None, horizon_days=40):
    today = today or timezone.localdate()
    gaps = []
    for clubroom in Clubroom.objects.filter(deleted_at__isnull=True).order_by("id"):
        if not surprise_state(clubroom)["ready"]:
            continue
        seen_kinds = set()
        for offset in range(1, horizon_days + 1):
            day = today + timedelta(days=offset)
            spec = due_event_spec(clubroom, day)
            if spec is None or spec["start_date"] != day:
                continue
            if spec["kind"] in seen_kinds or _event_exists(clubroom, spec):
                continue
            seen_kinds.add(spec["kind"])
            prompts = _prompts_for_spec(clubroom, spec)
            if len(prompts) < spec["count"]:
                gaps.append(_gap_payload(clubroom, spec, len(prompts)))
    return gaps


def open_door(*, door, user, now=None):
    now = now or timezone.now()
    event = door.event
    if event.status != STATUS_ACTIVE:
        return "Dieses Event ist nicht mehr aktiv."
    if not surprise_state(event.clubroom)["ready"]:
        return "Überraschungen sind gerade pausiert."
    if door.skipped_at is not None:
        return "Dieses Türchen wurde übersprungen."
    if not door.is_available(timezone.localdate(now)):
        return "Dieses Türchen öffnet sich erst an seinem Tag."
    if door.opened_at is None:
        door.opened_at = now
        door.opened_by = user
        door.save(update_fields=["opened_at", "opened_by", "updated_at"])
    return ""


def skip_door(*, door, user, now=None):
    now = now or timezone.now()
    event = door.event
    if event.status != STATUS_ACTIVE:
        return "Dieses Event ist nicht mehr aktiv."
    if not surprise_state(event.clubroom)["ready"]:
        return "Überraschungen sind gerade pausiert."
    if door.skipped_at is not None:
        return ""
    if door.opened_at is not None:
        return "Dieses Türchen ist bereits geöffnet."
    if not door.is_available(timezone.localdate(now)):
        return "Dieses Türchen öffnet sich erst an seinem Tag."
    door.skipped_at = now
    door.skipped_by = user
    door.save(update_fields=["skipped_at", "skipped_by", "updated_at"])
    return ""


def openable_door_for(clubroom, user, today=None):
    today = today or timezone.localdate()
    if not surprise_state(clubroom)["ready"]:
        return None
    event = SurpriseEvent.objects.filter(clubroom=clubroom, status=STATUS_ACTIVE).first()
    if event is None:
        return None
    for door in event.doors.filter(
        opened_at__isnull=True,
        skipped_at__isnull=True,
    ).order_by("day"):
        if door.is_available(today):
            return door
    return None
