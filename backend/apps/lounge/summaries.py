import random

from django.db.models import Q
from django.urls import reverse
from django.utils import timezone

from apps.calendar.models import (
    CATEGORY_DATE,
    STATUS_ACCEPTED,
    CalendarEntry,
    DateNight,
)
from apps.clubroom.models import Membership
from apps.clubroom.permissions import OWNER
from apps.deep_talk.models import TalkNote
from apps.gallery.models import GalleryImage
from apps.insights.models import STATUS_SHARED, Insight


def _short(text: str, length: int = 140) -> str:
    text = " ".join((text or "").split())
    if len(text) <= length:
        return text
    return text[: length - 1].rstrip() + "…"


def latest_visible_insight(*, clubroom, user):
    insight = (
        Insight.objects.filter(clubroom=clubroom)
        .filter(Q(status=STATUS_SHARED) | Q(author=user))
        .select_related("author")
        .first()
    )
    if insight is None:
        return None
    return {
        "title": insight.title,
        "body": _short(insight.body),
        "author": insight.author,
        "date": insight.created_at,
        "url": reverse("insights:index"),
    }


def latest_visible_talk_note(*, clubroom, user):
    note = (
        TalkNote.objects.filter(
            session__clubroom=clubroom,
            deleted_at__isnull=True,
        )
        .select_related("author", "session")
        .order_by("-created_at")
        .first()
    )
    if note is None:
        return None
    return {
        "text": _short(note.text, 150),
        "author": note.author,
        "date": note.created_at,
        "url": reverse("deep_talk:index"),
    }


def next_date_night(*, clubroom):
    now = timezone.now()
    date_night = (
        DateNight.objects.filter(
            clubroom=clubroom,
            status=STATUS_ACCEPTED,
            scheduled_for__gte=now,
        )
        .select_related("proposed_by")
        .order_by("scheduled_for")
        .first()
    )
    if date_night is not None:
        return {
            "title": date_night.motto,
            "date": date_night.scheduled_for,
            "author": date_night.proposed_by,
            "url": reverse("datenight:index"),
        }
    entry = (
        CalendarEntry.objects.filter(
            clubroom=clubroom,
            kind="event",
            category=CATEGORY_DATE,
            start_at__gte=now,
        )
        .order_by("start_at")
        .first()
    )
    if entry is None:
        return None
    return {
        "title": entry.title,
        "date": entry.start_at,
        "author": entry.created_by,
        "url": reverse("calendar:index"),
    }


def _random_image(queryset):
    count = queryset.count()
    if not count:
        return None
    return queryset.order_by("id")[random.randrange(count)]


def museum_memories(*, clubroom, user):
    own = _random_image(
        GalleryImage.objects.filter(
            album__clubroom=clubroom,
            uploaded_by=user,
        ).select_related("album", "uploaded_by")
    )
    partner_ids = list(
        Membership.objects.filter(
            clubroom=clubroom,
            revoked_at__isnull=True,
            role=OWNER,
        )
        .exclude(user=user)
        .values_list("user_id", flat=True)
    )
    partner = _random_image(
        GalleryImage.objects.filter(
            album__clubroom=clubroom,
            uploaded_by_id__in=partner_ids,
        ).select_related("album", "uploaded_by")
    )
    if own is None and partner is None:
        return None
    return {
        "own": own,
        "partner": partner,
        "partner_user": partner.uploaded_by if partner is not None else None,
    }
