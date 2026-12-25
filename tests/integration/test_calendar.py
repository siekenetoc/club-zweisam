from datetime import date

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import User
from apps.calendar.models import (
    CalendarEntry,
    CalendarFeedToken,
    SurpriseDoor,
    SurpriseEvent,
)
from apps.calendar.services import countdown_for, next_pitch
from apps.clubroom.models import Membership
from apps.clubroom.permissions import OWNER
from apps.clubroom.services import create_clubroom
from apps.feed.delivery import notification_text
from apps.feed.models import (
    EVENT_DATE_NIGHT_ACCEPTED,
    EVENT_DATE_NIGHT_PROPOSED,
    EVENT_PITCH_ACCEPTED,
    EVENT_PITCH_PROPOSED,
    FeedEvent,
    Notification,
)
from apps.feed.routing import event_category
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
    assert token.token_secret == raw
    response = client.get(reverse("calendar:feed", kwargs={"token": raw}))
    assert response.status_code == 200
    assert response["Content-Type"].startswith("text/calendar")
    assert "Candlelight" in response.content.decode()
    assert "Nur wir" not in response.content.decode()
    CalendarFeedToken.objects.filter(pk=token.pk).update(revoked_at=timezone.now())
    assert client.get(reverse("calendar:feed", kwargs={"token": raw})).status_code == 404


def test_calendar_feed_link_persists_after_navigation(client):
    clubroom, owner, _ = make_room()
    client.force_login(owner)
    response = client.post(reverse("calendar:regenerate_feed"), {"include_details": "on"})
    assert response.status_code == 302
    raw = CalendarFeedToken.objects.get(clubroom=clubroom, user=owner).token_secret
    feed_path = reverse("calendar:feed", kwargs={"token": raw})

    response = client.get(reverse("calendar:index"))
    body = response.content.decode()
    assert response.status_code == 200
    assert feed_path in body
    assert f'href="http://testserver{feed_path}"' in body
    assert body.index('id="abo"') > body.index('id="eintrag"')

    response = client.get(reverse("calendar:index"), {"ansicht": "woche"})
    assert feed_path in response.content.decode()

    client.logout()
    client.force_login(owner)
    response = client.get(reverse("calendar:index"))
    assert feed_path in response.content.decode()


def test_calendar_backfills_persistent_secret_from_session(client):
    clubroom, owner, _ = make_room()
    raw = "legacy-feed-token"
    token = CalendarFeedToken.objects.create(
        clubroom=clubroom,
        user=owner,
        token_hash=CalendarFeedToken.hash(raw),
    )
    client.force_login(owner)
    session = client.session
    session["calendar_feed_raw"] = raw
    session.save()

    response = client.get(reverse("calendar:index"))
    assert response.status_code == 200
    token.refresh_from_db()
    assert token.token_secret == raw
    assert reverse("calendar:feed", kwargs={"token": raw}) in response.content.decode()


def test_calendar_views_and_date_prefill(client):
    clubroom, owner, _ = make_room()
    client.force_login(owner)
    for view in ("tag", "woche", "monat", "agenda"):
        response = client.get(reverse("calendar:index"), {"ansicht": view, "datum": "2026-12-04"})
        assert response.status_code == 200
    response = client.get(reverse("calendar:index"), {"ansicht": "tag", "datum": "2026-12-04"})
    assert response.context["form"].initial["start_at"].date().isoformat() == "2026-12-04"


def test_month_view_navigation_covers_months_and_years(client):
    _, owner, _ = make_room()
    client.force_login(owner)
    response = client.get(reverse("calendar:index"), {"ansicht": "monat", "datum": "2026-11-30"})
    assert response.status_code == 200
    assert response.context["month_label"] == "November"
    assert response.context["prev_date"] == date(2026, 10, 1)
    assert response.context["next_date"] == date(2026, 12, 1)
    assert response.context["prev_year_date"] == date(2025, 11, 1)
    assert response.context["next_year_date"] == date(2027, 11, 1)


def test_month_view_shows_entry_in_next_month(client):
    clubroom, owner, _ = make_room()
    CalendarEntry.objects.create(
        clubroom=clubroom,
        created_by=owner,
        kind="event",
        title="Dezembertermin",
        start_at=timezone.datetime(2026, 12, 2, 21, 0, tzinfo=timezone.get_current_timezone()),
    )
    client.force_login(owner)
    response = client.get(
        reverse("calendar:index"), {"ansicht": "monat", "jahr": 2026, "monat": 12}
    )
    assert response.status_code == 200
    assert response.context["year"] == 2026
    assert response.context["month"] == 12
    assert [entry.title for entry in response.context["entries"]] == ["Dezembertermin"]
    assert any(
        day["date"] == date(2026, 12, 2) and day["entries"]
        for week in response.context["calendar_weeks"]
        for day in week
        if day["date"]
    )


def test_calendar_requires_login(client):
    assert client.get(reverse("calendar:index")).status_code == 302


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


def test_datenight_notification_uses_naehe_category():
    assert event_category(EVENT_DATE_NIGHT_PROPOSED) == "naehe"
    assert event_category(EVENT_DATE_NIGHT_ACCEPTED) == "naehe"


def test_other_pitch_notification_omits_datenight(client):
    from apps.calendar.models import DateNight

    clubroom, owner, partner = make_room()
    client.force_login(owner)
    scheduled = (timezone.now() + timezone.timedelta(days=2)).strftime("%Y-%m-%dT%H:%M")
    response = client.post(
        reverse("datenight:index"),
        {
            "scheduled_for": scheduled,
            "motto": "Klettern",
            "category": "abenteuer",
            "note": "",
        },
    )
    assert response.status_code == 302
    night = DateNight.objects.get(clubroom=clubroom)
    assert night.category == "abenteuer"
    assert FeedEvent.objects.filter(event_type=EVENT_PITCH_PROPOSED).exists()
    assert not FeedEvent.objects.filter(event_type=EVENT_DATE_NIGHT_PROPOSED).exists()
    notification = Notification.objects.get(user=partner)
    assert notification.event_type == EVENT_PITCH_PROPOSED
    assert notification.link_path == reverse("calendar:index")
    push_text = notification_text(notification.event_type)
    assert "datenight" not in push_text.lower()
    assert reverse("calendar:index") in push_text
    system_message = Message.objects.get(clubroom=clubroom, kind=KIND_SYSTEM)
    assert system_message.body == "Abenteuer vorgeschlagen."
    assert "datenight" not in system_message.body.lower()
    assert system_message.link_path == reverse("calendar:index")
    assert "datenight" not in system_message.link_label.lower()


def test_other_pitch_accept_uses_category_instead_of_datenight(client):
    from apps.calendar.models import DateNight

    clubroom, owner, partner = make_room()
    night = DateNight.objects.create(
        clubroom=clubroom,
        proposed_by=owner,
        scheduled_for=timezone.now() + timezone.timedelta(days=3),
        motto="Waldbaden",
        category="ritual",
    )
    client.force_login(partner)
    response = client.post(
        reverse("datenight:respond", kwargs={"pk": night.pk}), {"action": "accept"}
    )
    assert response.status_code == 302
    entry = CalendarEntry.objects.get(clubroom=clubroom)
    assert entry.title == "Ritual: Waldbaden"
    assert Notification.objects.filter(user=owner, event_type=EVENT_PITCH_ACCEPTED).exists()
    system_message = Message.objects.get(clubroom=clubroom, kind=KIND_SYSTEM)
    assert system_message.body == "Ritual bestätigt."
    assert "datenight" not in system_message.body.lower()


def test_datenight_is_reachable_from_global_context(client):
    clubroom, owner, _ = make_room()
    client.force_login(owner)
    response = client.get(reverse("lounge:index"))
    assert response.context["nav_date_night_available"] is True
    content = response.content.decode()
    assert 'href="/datenight/"' in content
    assert "DateNight" in content


def test_calendar_create_with_other_category(client):
    clubroom, owner, _ = make_room()
    client.force_login(owner)
    response = client.post(
        reverse("calendar:index"),
        {
            "kind": "event",
            "category": "sonstiges",
            "title": "Spaziergang",
            "description": "",
            "start_at": "2026-11-28T10:00",
            "end_at": "",
            "all_day": "",
        },
    )
    assert response.status_code == 302
    entry = CalendarEntry.objects.get(clubroom=clubroom)
    assert entry.category == "sonstiges"
    assert entry.get_category_display() == "Sonstiges"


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


def make_surprise_event(clubroom, start_date, length=2):
    return SurpriseEvent.objects.create(
        clubroom=clubroom,
        kind="weekend",
        title="Kleine Überraschung",
        start_date=start_date,
        end_date=start_date + timezone.timedelta(days=length - 1),
        status="active",
        is_system=True,
    )


def test_surprise_door_htmx_returns_partial(client):
    clubroom, owner, _ = make_room()
    today = timezone.localdate()
    event = make_surprise_event(clubroom, today)
    door = SurpriseDoor.objects.create(
        event=event,
        day=1,
        title="Heute",
        content="Ein kleiner Impuls",
        category="erinnerung",
    )
    client.force_login(owner)
    response = client.post(
        reverse("calendar:surprise_open", kwargs={"pk": door.pk}),
        HTTP_HX_REQUEST="true",
    )
    assert response.status_code == 200
    body = response.content.decode()
    assert "<html" not in body
    assert "Heute" in body
    assert "Ein kleiner Impuls" in body
    assert "Türchen 1 öffnen" not in body
    door.refresh_from_db()
    assert door.opened_at is not None


def test_surprise_door_htmx_shows_unavailable_error(client):
    clubroom, owner, _ = make_room()
    today = timezone.localdate()
    event = make_surprise_event(clubroom, today)
    door = SurpriseDoor.objects.create(event=event, day=2, title="Morgen", content="Noch verborgen")
    client.force_login(owner)
    response = client.post(
        reverse("calendar:surprise_open", kwargs={"pk": door.pk}),
        HTTP_HX_REQUEST="true",
    )
    assert response.status_code == 200
    body = response.content.decode()
    assert "erst an seinem Tag" in body
    assert "Noch verborgen" not in body


def test_surprise_door_opens_only_on_its_day(client):
    clubroom, owner, _ = make_room()
    today = timezone.localdate()
    event = make_surprise_event(clubroom, today)
    first = SurpriseDoor.objects.create(
        event=event, day=1, title="Heute", content="Ein kleiner Impuls"
    )
    second = SurpriseDoor.objects.create(
        event=event, day=2, title="Morgen", content="Noch verborgen"
    )
    assert first.is_available(today)
    assert not second.is_available(today)
    client.force_login(owner)
    response = client.post(reverse("calendar:surprise_open", kwargs={"pk": first.pk}))
    assert response.status_code == 302
    first.refresh_from_db()
    assert first.opened_at is not None


def test_surprises_live_response_is_204_when_unchanged(client):
    clubroom, owner, _ = make_room()
    today = timezone.localdate()
    event = make_surprise_event(clubroom, today)
    SurpriseDoor.objects.create(event=event, day=1, title="Heute", content="Ein kleiner Impuls")
    client.force_login(owner)
    response = client.get(reverse("calendar:surprises"))
    assert response.status_code == 200
    body = response.content.decode()
    assert 'id="live-surprises"' in body
    assert reverse("calendar:surprises_live") in body
    version = response.context["live_version"]
    live = client.get(reverse("calendar:surprises_live"), {"v": version})
    assert live.status_code == 204


def test_surprises_live_updates_when_partner_opens_door(client):
    clubroom, owner, partner = make_room()
    today = timezone.localdate()
    event = make_surprise_event(clubroom, today)
    door = SurpriseDoor.objects.create(
        event=event, day=1, title="Heute", content="Ein kleiner Impuls"
    )
    client.force_login(owner)
    page = client.get(reverse("calendar:surprises"))
    old_version = page.context["live_version"]
    assert "Türchen 1 öffnen" in page.content.decode()

    client.force_login(partner)
    opened = client.post(reverse("calendar:surprise_open", kwargs={"pk": door.pk}))
    assert opened.status_code == 302

    client.force_login(owner)
    live = client.get(reverse("calendar:surprises_live"), {"v": old_version})
    assert live.status_code == 200
    body = live.content.decode()
    assert "Heute" in body
    assert "Ein kleiner Impuls" in body
    assert "Türchen 1 öffnen" not in body
    new_version = live.context["live_version"]
    assert new_version != old_version
    assert client.get(reverse("calendar:surprises_live"), {"v": new_version}).status_code == 204
