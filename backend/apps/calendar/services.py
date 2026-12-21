from datetime import timedelta

from django.utils import timezone

from apps.calendar.models import KIND_EVENT, CalendarEntry


def next_pitch(clubroom, now=None):
    now = now or timezone.now()
    return (
        CalendarEntry.objects.filter(
            clubroom=clubroom,
            kind=KIND_EVENT,
            is_done=False,
            start_at__gte=now,
        )
        .select_related("created_by")
        .order_by("start_at")
        .first()
    )


def countdown_for(target, now=None):
    now = now or timezone.now()
    delta = target - now
    total_minutes = max(0, int(delta.total_seconds() // 60))
    return {
        "days": total_minutes // (24 * 60),
        "hours": (total_minutes % (24 * 60)) // 60,
        "minutes": total_minutes % 60,
        "is_today": target.date() == now.date(),
        "is_past": delta.total_seconds() <= 0,
    }


def upcoming_pitches(clubroom, days=7, now=None):
    now = now or timezone.now()
    return CalendarEntry.objects.filter(
        clubroom=clubroom,
        kind=KIND_EVENT,
        is_done=False,
        start_at__gte=now,
        start_at__lte=now + timedelta(days=days),
    ).order_by("start_at")
