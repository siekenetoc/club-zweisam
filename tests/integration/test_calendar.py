import pytest
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import User
from apps.calendar.models import AdventCalendar, AdventDoor, CalendarEntry, CalendarFeedToken
from apps.calendar.services import countdown_for, next_pitch
from apps.clubroom.models import Membership
from apps.clubroom.permissions import OWNER
from apps.clubroom.services import create_clubroom
from apps.feed.models import EVENT_DATE_NIGHT_ACCEPTED, FeedEvent, Notification
from apps.messaging.models import KIND_SYSTEM, Message

pytestmark = pytest.mark.django_db


def make_room():
    owner = User.objects.create_user(
        username="kalender", email="kalender@example.com", password="sehr-geheim-1234"
    )
    partner = User.objects.create_user(
        username="kalender2", email="kalender2@example.com", password="sehr-geheim-1234"
    )
    clubroom = create_clubroom(user=owner, name="Kalenderraum", safe_word="Anker")
    Membership.objects.create(clubroom=clubroom, user=partner, role=OWNER)
    return clubroom, owner, partner


def test_calendar_is_wired_for_owner(client):
    clubroom, owner, partner = make_room()
    client.force_login(owner)
    response = client.get(reverse("calendar:index"))
    assert response.status_code == 200
    assert "Kalender" in response.content.decode()
    client.force_login(partner)
    assert client.get(reverse("calendar:index")).status_code == 200


def test_calendar_ics_feed_and_token_revocation(client):
    from apps.calendar.models import CalendarEntry

    clubroom, owner, _ = make_room()
    CalendarEntry.objects.create(
        clubroom=clubroom,
        created_by=owner,
        kind="event",
        title="Candlelight",
        description="Nur wir",
        start_at=timezone.now(),
        all_day=False,
    )
    token, raw = CalendarFeedToken.issue(clubroom=clubroom, user=owner)
    response = client.get(reverse("calendar:feed", kwargs={"token": raw}))
    assert response.status_code == 200
    assert response["Content-Type"].startswith("text/calendar")
    assert "Candlelight" in response.content.decode()
    assert "Nur wir" not in response.content.decode()
    CalendarFeedToken.objects.filter(pk=token.pk).update(revoked_at=timezone.now())
    assert client.get(reverse("calendar:feed", kwargs={"token": raw})).status_code == 404


def test_calendar_views_and_date_prefill(client):
    clubroom, owner, _ = make_room()
    client.force_login(owner)
    for view in ("tag", "woche", "monat", "agenda"):
        response = client.get(reverse("calendar:index"), {"ansicht": view, "datum": "2026-12-04"})
        assert response.status_code == 200
    response = client.get(reverse("calendar:index"), {"ansicht": "tag", "datum": "2026-12-04"})
    assert response.context["form"].initial["start_at"].date().isoformat() == "2026-12-04"


def test_datenight_accept_creates_calendar_entry(client):
    from apps.calendar.models import DateNight

    clubroom, owner, partner = make_room()
    night = DateNight.objects.create(
        clubroom=clubroom,
        proposed_by=owner,
        scheduled_for=timezone.now() + timezone.timedelta(days=3),
        motto="Kerzen und Tee",
    )
    client.force_login(partner)
    response = client.post(
        reverse("datenight:respond", kwargs={"pk": night.pk}), {"action": "accept"}
    )
    assert response.status_code == 302
    night.refresh_from_db()
    assert night.status == "accepted"
    entry = CalendarEntry.objects.get(clubroom=clubroom, title__contains="Kerzen")
    assert night.calendar_entry_id == entry.pk
    assert entry.category == "date"
    assert FeedEvent.objects.filter(event_type=EVENT_DATE_NIGHT_ACCEPTED).exists()
    assert Notification.objects.filter(user=owner, event_type=EVENT_DATE_NIGHT_ACCEPTED).exists()
    system_message = Message.objects.get(clubroom=clubroom, kind=KIND_SYSTEM)
    assert "DateNight bestätigt" in system_message.body


def test_datenight_is_reachable_from_global_context(client):
    clubroom, owner, _ = make_room()
    client.force_login(owner)
    response = client.get(reverse("lounge:index"))
    assert response.context["nav_date_night_available"] is True
    content = response.content.decode()
    assert 'href="/datenight/"' in content
    assert "DateNight" in content


def test_calendar_create_and_task_toggle(client):
    clubroom, owner, _ = make_room()
    client.force_login(owner)
    response = client.post(
        reverse("calendar:index"),
        {
            "kind": "task",
            "title": "Blumen",
            "description": "",
            "start_at": "2026-11-28T10:00",
            "end_at": "",
            "all_day": "",
        },
    )
    assert response.status_code == 302
    entry = CalendarEntry.objects.get(clubroom=clubroom)
    assert entry.title == "Blumen"
    client.post(reverse("calendar:toggle_task", kwargs={"pk": entry.pk}))
    entry.refresh_from_db()
    assert entry.is_done is True


def test_next_pitch_and_countdown_ignore_tasks_and_past_entries():
    clubroom, owner, _ = make_room()
    CalendarEntry.objects.create(
        clubroom=clubroom,
        created_by=owner,
        kind="task",
        title="Aufgabe",
        start_at=timezone.now() + timezone.timedelta(days=1),
    )
    future = CalendarEntry.objects.create(
        clubroom=clubroom,
        created_by=owner,
        kind="event",
        category="ritual",
        title="Sonntagsritual",
        start_at=timezone.now() + timezone.timedelta(days=2, hours=3),
    )
    assert next_pitch(clubroom) == future
    countdown = countdown_for(future.start_at)
    assert countdown["days"] == 2
    assert countdown["is_past"] is False


def test_advent_calendar_opens_only_on_its_day(client):
    clubroom, owner, _ = make_room()
    calendar = AdventCalendar.objects.create(
        clubroom=clubroom,
        title="Unser Advent",
        start_date=timezone.localdate(),
        length=7,
        created_by=owner,
    )
    first = AdventDoor.objects.create(
        calendar=calendar, day=1, title="Heute", content="Ein kleiner Impuls"
    )
    second = AdventDoor.objects.create(
        calendar=calendar, day=2, title="Morgen", content="Noch verborgen"
    )
    assert first.is_available()
    assert not second.is_available()
    client.force_login(owner)
    response = client.post(reverse("calendar:advent_open", kwargs={"pk": first.pk}))
    assert response.status_code == 302
    first.refresh_from_db()
    assert first.opened_at is not None
