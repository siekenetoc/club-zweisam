from datetime import date, timedelta

import pytest
from django.core.exceptions import ValidationError
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import User
from apps.calendar.models import (
    KIND_ADVENT,
    KIND_THEME_WEEK,
    KIND_WEEKEND,
    STATUS_ACTIVE,
    STATUS_CANCELLED,
    STATUS_COMPLETED,
    SurpriseDoor,
    SurpriseEvent,
    SurprisePause,
    SurprisePrompt,
)
from apps.calendar.surprises import (
    content_gaps,
    ensure_events_for_clubroom,
    grace_days_for_kind,
    history_events_for_clubroom,
    lounge_announcement_state,
    select_prompts,
    theme_week_start_for,
    theme_week_theme_for,
    toggle_surprise_pause,
    upcoming_content_gaps,
    weekend_category_for,
)
from apps.clubroom.models import Membership
from apps.clubroom.permissions import GUEST, MODERATOR, OWNER
from apps.clubroom.services import create_clubroom
from apps.content_studio.models import ContentDraft, ContentUsage
from apps.content_studio.services.generation import generate_candidates
from apps.content_studio.services.publishing import approve_draft
from apps.feed.models import EVENT_SURPRISE_READY, FeedEvent, Notification

pytestmark = pytest.mark.django_db

SATURDAY = date(2027, 5, 1)
SUNDAY = date(2027, 5, 2)
SATURDAY_JUNE = date(2027, 6, 5)


def make_room(name="Überraschungsraum"):
    suffix = User.objects.count()
    anna = User.objects.create_user(
        username=f"anna{suffix}", email=f"anna{suffix}@example.com", password="sehr-geheim-1234"
    )
    bea = User.objects.create_user(
        username=f"bea{suffix}", email=f"bea{suffix}@example.com", password="sehr-geheim-1234"
    )
    clubroom = create_clubroom(user=anna, name=name, safe_word="Anker")
    Membership.objects.create(clubroom=clubroom, user=bea, role=OWNER)
    return clubroom, anna, bea


def make_event(clubroom, *, start_date, length=2, kind=KIND_WEEKEND, title="Kleine Überraschung"):
    return SurpriseEvent.objects.create(
        clubroom=clubroom,
        kind=kind,
        title=title,
        start_date=start_date,
        end_date=start_date + timedelta(days=length - 1),
        status=STATUS_ACTIVE,
        is_system=True,
    )


def test_weekend_event_starts_saturday_and_never_runs_twice():
    clubroom, anna, bea = make_room()
    result = ensure_events_for_clubroom(clubroom, today=SATURDAY)
    event = result["created"]
    assert event is not None
    assert event.kind == KIND_WEEKEND
    assert event.start_date == SATURDAY
    assert event.end_date == SUNDAY
    assert event.doors.count() == 2
    assert event.doors.values_list("category", flat=True).distinct().count() == 1
    assert event.doors.values_list("prompt_family", flat=True).distinct().count() == 2
    assert (
        ContentUsage.objects.filter(
            clubroom=clubroom, content_type="calendar.surprise_prompt"
        ).count()
        == 2
    )

    notifications = Notification.objects.filter(clubroom=clubroom, event_type=EVENT_SURPRISE_READY)
    assert notifications.count() == 2
    assert set(notifications.values_list("user_id", flat=True)) == {anna.pk, bea.pk}
    first_door = event.doors.get(day=1)
    second_door = event.doors.get(day=2)
    assert first_door.notified_at is not None
    assert second_door.notified_at is None

    again = ensure_events_for_clubroom(clubroom, today=SATURDAY)
    assert again["created"] is None
    assert (
        Notification.objects.filter(clubroom=clubroom, event_type=EVENT_SURPRISE_READY).count() == 2
    )
    sunday_result = ensure_events_for_clubroom(clubroom, today=SUNDAY)
    assert sunday_result["created"] is None
    assert SurpriseEvent.objects.filter(clubroom=clubroom, status=STATUS_ACTIVE).count() == 1
    assert SurpriseEvent.objects.filter(clubroom=clubroom).count() == 1
    notifications = Notification.objects.filter(clubroom=clubroom, event_type=EVENT_SURPRISE_READY)
    assert notifications.count() == 4
    second_door.refresh_from_db()
    assert second_door.notified_at is not None
    feed_events = FeedEvent.objects.filter(clubroom=clubroom, event_type=EVENT_SURPRISE_READY)
    assert feed_events.count() == 2
    for feed_event in feed_events:
        assert feed_event.metadata == {}
        assert feed_event.target_type == ""
        assert feed_event.target_id == ""
    link_paths = str(list(notifications.values_list("link_path", flat=True)))
    for door in (first_door, second_door):
        assert door.title not in link_paths
        assert door.content not in link_paths


def test_weekend_sunday_catch_up_and_notification_only_for_today():
    clubroom, _, _ = make_room()
    result = ensure_events_for_clubroom(clubroom, today=SUNDAY)
    event = result["created"]
    assert event is not None
    assert event.start_date == SATURDAY
    assert event.end_date == SUNDAY
    first = event.doors.get(day=1)
    second = event.doors.get(day=2)
    assert first.is_available(SUNDAY)
    assert second.is_available(SUNDAY)
    assert first.notified_at is None
    assert second.notified_at is not None


def test_two_owners_are_required_for_activation():
    owner = User.objects.create_user(
        username="solo", email="solo@example.com", password="sehr-geheim-1234"
    )
    clubroom = create_clubroom(user=owner, name="Solo", safe_word="Anker")
    result = ensure_events_for_clubroom(clubroom, today=SATURDAY)
    assert result["created"] is None
    assert result["gap"] is None
    assert SurpriseEvent.objects.filter(clubroom=clubroom).count() == 0


def test_theme_week_runs_once_per_month_only_on_chosen_monday():
    clubroom, _, _ = make_room()
    chosen_start = theme_week_start_for(clubroom, 2027, 3)
    chosen_theme = theme_week_theme_for(clubroom, 2027, 3)
    assert chosen_start is not None
    assert chosen_start.weekday() == 0
    assert (chosen_start + timedelta(days=6)).month == 3

    for day in (date(2027, 3, 1), date(2027, 3, 8), date(2027, 3, 15), date(2027, 3, 22)):
        ensure_events_for_clubroom(clubroom, today=day)
    events = SurpriseEvent.objects.filter(clubroom=clubroom, kind=KIND_THEME_WEEK)
    assert events.count() == 1
    event = events.get()
    assert event.start_date == chosen_start
    assert event.theme == chosen_theme
    assert event.doors.count() == 7
    assert all(chosen_theme in (door.source_prompt.themes or []) for door in event.doors.all())
    assert event.theme_label


def test_theme_week_never_runs_in_december():
    clubroom, _, _ = make_room()
    assert theme_week_start_for(clubroom, 2027, 12) is None
    result = ensure_events_for_clubroom(clubroom, today=date(2027, 12, 27))
    assert result["created"] is None
    assert SurpriseEvent.objects.filter(clubroom=clubroom).count() == 0


def test_productive_legacy_advent_calendar_is_continued_instead_of_duplicated(client, monkeypatch):
    clubroom, anna, _ = make_room()
    monkeypatch.setattr(timezone, "localdate", lambda: date(2027, 12, 21))
    legacy = SurpriseEvent.objects.create(
        clubroom=clubroom,
        kind=KIND_ADVENT,
        title="Adventskalender 2026",
        start_date=date(2027, 12, 1),
        end_date=date(2027, 12, 24),
        status=STATUS_COMPLETED,
        is_system=False,
    )
    opened_door = SurpriseDoor.objects.create(
        event=legacy,
        day=1,
        title="Ein leiser Anfang",
        content="Bereits geöffneter Inhalt",
        opened_at=timezone.now(),
        opened_by=anna,
    )
    available_door = SurpriseDoor.objects.create(
        event=legacy,
        day=21,
        title="Ein später Gedanke",
        content="Noch nicht geöffnet",
    )
    result = ensure_events_for_clubroom(clubroom, today=date(2027, 12, 21))
    assert result["created"] == legacy
    legacy.refresh_from_db()
    assert legacy.status == STATUS_ACTIVE
    assert legacy.title == "Adventskalender 2026"
    assert not SurpriseEvent.objects.filter(
        clubroom=clubroom, kind=KIND_ADVENT, is_system=True
    ).exists()
    assert SurpriseDoor.objects.filter(event=legacy).count() == 2

    ensure_events_for_clubroom(clubroom, today=date(2027, 12, 21))
    assert SurpriseEvent.objects.filter(clubroom=clubroom, status=STATUS_ACTIVE).count() == 1

    client.force_login(anna)
    response = client.get(reverse("calendar:surprises"))
    body = response.content.decode()
    assert "Adventskalender 2026" in body
    assert "Gemeinsam durch den Advent" not in body
    assert "Ein Türchen pro Tag" in body
    assert "surprise-door--available" in body
    assert "Bereits geöffneter Inhalt" in body
    assert "Noch nicht geöffnet" not in body
    opened_door.refresh_from_db()
    assert opened_door.opened_at is not None
    available_door.refresh_from_db()
    assert available_door.opened_at is None


def test_advent_event_has_priority_and_catches_up_without_past_notifications():
    clubroom, _, _ = make_room()
    result = ensure_events_for_clubroom(clubroom, today=date(2027, 12, 5))
    event = result["created"]
    assert event is not None
    assert event.kind == KIND_ADVENT
    assert event.start_date == date(2027, 12, 1)
    assert event.end_date == date(2027, 12, 24)
    assert event.doors.count() == 24
    texts = list(event.doors.values_list("content", flat=True))
    assert len(set(texts)) == 24
    assert event.doors.get(day=4).notified_at is None
    assert event.doors.get(day=5).notified_at is not None
    assert event.doors.get(day=6).notified_at is None


def test_seed_prompt_pool_covers_categories_and_themes():
    from apps.calendar.models import PROMPT_CATEGORY_KEYS, THEME_KEYS

    prompts = list(SurprisePrompt.objects.all())
    assert len(prompts) >= 120
    assert {prompt.category for prompt in prompts} == set(PROMPT_CATEGORY_KEYS)
    theme_keys = set(THEME_KEYS)
    for prompt in prompts:
        assert set(prompt.themes or []).issubset(theme_keys)
    for theme in THEME_KEYS:
        assert sum(1 for prompt in prompts if theme in (prompt.themes or [])) >= 14
    assert len({prompt.text for prompt in prompts}) == len(prompts)


def test_management_command_reports_created_events_and_gaps(monkeypatch):
    from io import StringIO

    from django.core.management import call_command

    monkeypatch.setattr(
        "apps.calendar.management.commands.ensure_surprise_events.ensure_all_surprise_events",
        lambda: {
            "created": 1,
            "gaps": [
                {
                    "clubroom_name": "Testraum",
                    "kind_label": "Adventskalender",
                    "theme_label": "Adventszeit",
                    "available": 3,
                    "needed": 24,
                }
            ],
        },
    )
    monkeypatch.setattr(
        "apps.calendar.management.commands.ensure_surprise_events.upcoming_content_gaps",
        lambda: [
            {
                "clubroom_name": "Vorschauraum",
                "kind_label": "Wochenend-Überraschung",
                "theme_label": "Neugier",
                "available": 1,
                "needed": 2,
            }
        ],
    )
    out = StringIO()
    call_command("ensure_surprise_events", stdout=out)
    output = out.getvalue()
    assert "1 Überraschungs-Event" in output
    assert "Inhaltslücke" in output
    assert "Testraum" in output
    assert "3/24" in output
    assert "Bevorstehende Inhaltslücke" in output
    assert "Vorschauraum" in output


def test_prompts_do_not_repeat_and_prefer_unused_families():
    clubroom, _, _ = make_room()
    other_room, _, _ = make_room(name="Anderer Raum")
    SurprisePrompt.objects.all().delete()
    for family_key, texts in (
        ("familie-a", ("Aufgabe A eins für euch beide.", "Aufgabe A zwei für euch beide.")),
        ("familie-b", ("Aufgabe B eins für euch beide.", "Aufgabe B zwei für euch beide.")),
    ):
        for text in texts:
            SurprisePrompt.objects.create(
                family_key=family_key,
                category="erinnerung",
                themes=["erinnerung"],
                title=f"Titel {family_key}",
                text=text,
            )

    first = select_prompts(clubroom=clubroom, count=2, seed="eins")
    assert len(first) == 2
    assert len({prompt.family_key for prompt in first}) == 2
    from apps.calendar.surprises import record_prompt_usage

    record_prompt_usage(clubroom, first, "test")
    second = select_prompts(clubroom=clubroom, count=2, seed="zwei")
    assert len(second) == 2
    assert {prompt.pk for prompt in second}.isdisjoint({prompt.pk for prompt in first})
    record_prompt_usage(clubroom, second, "test")
    assert select_prompts(clubroom=clubroom, count=1, seed="drei") == []

    other = select_prompts(clubroom=other_room, count=2, seed="eins")
    assert len(other) == 2


def test_exhausted_pool_blocks_event_and_is_reported_as_gap(monkeypatch):
    clubroom, anna, _ = make_room()
    SurprisePrompt.objects.all().delete()
    category = weekend_category_for(clubroom, SATURDAY)
    SurprisePrompt.objects.create(
        family_key="einzige-familie",
        category=category,
        themes=["naehe"],
        title="Eine Aufgabe",
        text="Die einzige passende Aufgabe für dieses Wochenende.",
    )

    result = ensure_events_for_clubroom(clubroom, today=SATURDAY)
    assert result["created"] is None
    assert result["gap"] is not None
    assert result["gap"]["kind"] == KIND_WEEKEND
    assert result["gap"]["needed"] == 2
    assert result["gap"]["available"] == 1
    assert SurpriseEvent.objects.filter(clubroom=clubroom).count() == 0
    gaps = content_gaps(today=SATURDAY)
    assert len(gaps) == 1
    assert gaps[0]["clubroom"].pk == clubroom.pk

    SurprisePrompt.objects.create(
        family_key="zweite-familie",
        category=category,
        themes=["naehe"],
        title="Noch eine Aufgabe",
        text="Die zweite passende Aufgabe für dieses Wochenende.",
    )
    created = ensure_events_for_clubroom(clubroom, today=SATURDAY)["created"]
    assert created is not None
    assert content_gaps(today=SATURDAY) == []

    admin = User.objects.create_superuser(
        username="root", email="root@example.com", password="sehr-geheim-1234"
    )
    monkeypatch.setattr("apps.admin_panel.views.content_gaps", lambda: [result["gap"]])
    monkeypatch.setattr("apps.admin_panel.views.is_platform_admin", lambda user: True)
    from django.test import Client

    client = Client()
    client.force_login(admin)
    response = client.get(reverse("admin_panel:dashboard"))
    assert response.status_code == 200
    body = response.content.decode()
    assert "Überraschungs-Inhalte" in body
    assert clubroom.name in body


def test_pause_cancels_active_event_and_blocks_new_until_resumed():
    clubroom, anna, _ = make_room()
    ensure_events_for_clubroom(clubroom, today=SATURDAY)
    event = SurpriseEvent.objects.get(clubroom=clubroom, status=STATUS_ACTIVE)

    assert toggle_surprise_pause(clubroom=clubroom, user=anna) is True
    event.refresh_from_db()
    assert event.status == STATUS_CANCELLED
    assert ensure_events_for_clubroom(clubroom, today=SATURDAY_JUNE)["created"] is None
    assert not SurpriseEvent.objects.filter(clubroom=clubroom, status=STATUS_ACTIVE).exists()

    assert toggle_surprise_pause(clubroom=clubroom, user=anna) is False
    created = ensure_events_for_clubroom(clubroom, today=SATURDAY_JUNE)["created"]
    assert created is not None
    assert created.status == STATUS_ACTIVE


def test_surprise_page_hides_sealed_content_and_reveals_after_first_open(client):
    clubroom, anna, bea = make_room()
    today = timezone.localdate()
    event = make_event(clubroom, start_date=today, length=2)
    first = SurpriseDoor.objects.create(
        event=event, day=1, title="Heutiger Titel", content="Heutiger geheimer Impuls"
    )
    future = SurpriseDoor.objects.create(
        event=event, day=2, title="Zukünftiger Titel", content="Zukünftiger geheimer Impuls"
    )
    client.force_login(anna)
    response = client.get(reverse("calendar:surprises"))
    assert response.status_code == 200
    body = response.content.decode()
    assert "Heutiger geheimer Impuls" not in body
    assert "Heutiger Titel" not in body
    assert "Zukünftiger geheimer Impuls" not in body
    assert "Zukünftiger Titel" not in body
    assert "surprise-door--available" in body
    assert 'x-data="surpriseDoor"' in body
    assert 'x-on:click="handleClick($event)"' in body
    assert "Heute nicht" in body
    assert "Kalender anlegen" not in body
    assert reverse("calendar:surprise_open", kwargs={"pk": first.pk}) in body

    response = client.post(
        reverse("calendar:surprise_open", kwargs={"pk": future.pk}),
        HTTP_HX_REQUEST="true",
    )
    assert response.status_code == 200
    assert "erst an seinem Tag" in response.content.decode()
    assert "Zukünftiger geheimer Impuls" not in response.content.decode()

    response = client.post(
        reverse("calendar:surprise_open", kwargs={"pk": first.pk}),
        HTTP_HX_REQUEST="true",
    )
    assert response.status_code == 200
    body = response.content.decode()
    assert "Heutiger Titel" in body
    assert "Heutiger geheimer Impuls" in body
    assert "surprise-door--reveal" in body
    first.refresh_from_db()
    assert first.opened_by == anna
    opened_at = first.opened_at

    response = client.post(
        reverse("calendar:surprise_open", kwargs={"pk": first.pk}),
        HTTP_HX_REQUEST="true",
    )
    assert response.status_code == 200
    first.refresh_from_db()
    assert first.opened_at == opened_at
    assert first.opened_by == anna

    client.force_login(bea)
    body = client.get(reverse("calendar:surprises")).content.decode()
    assert "Heutiger Titel" in body
    assert "Heutiger geheimer Impuls" in body
    assert "surprise-door--reveal" not in body
    assert "Zukünftiger geheimer Impuls" not in body


def test_skip_door_hides_content_and_pause_blocks_opening(client):
    clubroom, anna, bea = make_room()
    today = timezone.localdate()
    event = make_event(clubroom, start_date=today, length=1)
    door = SurpriseDoor.objects.create(event=event, day=1, title="Titel", content="Nicht zeigen")
    SurprisePause.objects.create(clubroom=clubroom, user=bea)
    client.force_login(anna)
    response = client.post(
        reverse("calendar:surprise_open", kwargs={"pk": door.pk}),
        HTTP_HX_REQUEST="true",
    )
    assert "pausiert" in response.content.decode()
    assert "Nicht zeigen" not in response.content.decode()

    SurprisePause.objects.filter(clubroom=clubroom, user=bea).delete()
    response = client.post(
        reverse("calendar:surprise_skip", kwargs={"pk": door.pk}),
        HTTP_HX_REQUEST="true",
    )
    assert response.status_code == 200
    body = response.content.decode()
    assert "übersprungen" in body
    assert "Nicht zeigen" not in body
    door.refresh_from_db()
    assert door.skipped_by == anna
    assert door.opened_at is None

    response = client.post(
        reverse("calendar:surprise_open", kwargs={"pk": door.pk}),
        HTTP_HX_REQUEST="true",
    )
    assert "übersprungen" in response.content.decode()
    assert "Nicht zeigen" not in response.content.decode()


def test_surprises_are_owner_only_and_old_url_redirects(client):
    clubroom, _, _ = make_room()
    moderator = User.objects.create_user(
        username="mod", email="mod@example.com", password="sehr-geheim-1234"
    )
    guest = User.objects.create_user(
        username="gast", email="gast@example.com", password="sehr-geheim-1234"
    )
    Membership.objects.create(clubroom=clubroom, user=moderator, role=MODERATOR)
    Membership.objects.create(clubroom=clubroom, user=guest, role=GUEST)
    client.force_login(moderator)
    assert client.get(reverse("calendar:surprises")).status_code == 403
    client.force_login(guest)
    assert client.get(reverse("calendar:surprises")).status_code == 403

    client.force_login(clubroom.created_by)
    response = client.get(reverse("calendar:advent"))
    assert response.status_code == 302
    assert response.url == reverse("calendar:surprises")


def test_pause_view_toggles_own_pause(client):
    clubroom, anna, _ = make_room()
    client.force_login(anna)
    response = client.post(reverse("calendar:surprise_pause"))
    assert response.status_code == 302
    assert SurprisePause.objects.filter(clubroom=clubroom, user=anna).exists()
    response = client.post(reverse("calendar:surprise_pause"))
    assert response.status_code == 302
    assert not SurprisePause.objects.filter(clubroom=clubroom, user=anna).exists()


def test_grace_defaults_and_history_visibility():
    clubroom, _, _ = make_room()
    assert grace_days_for_kind(KIND_ADVENT) == 3
    assert grace_days_for_kind(KIND_WEEKEND) == 1
    assert grace_days_for_kind(KIND_THEME_WEEK) == 1

    advent = SurpriseEvent.objects.create(
        clubroom=clubroom,
        kind=KIND_ADVENT,
        title="Adventskalender Test",
        start_date=date(2027, 12, 1),
        end_date=date(2027, 12, 24),
        status=STATUS_COMPLETED,
    )
    weekend = SurpriseEvent.objects.create(
        clubroom=clubroom,
        kind=KIND_WEEKEND,
        title="Wochenende Test",
        start_date=date(2027, 5, 1),
        end_date=date(2027, 5, 2),
        status=STATUS_COMPLETED,
    )
    theme_week = SurpriseEvent.objects.create(
        clubroom=clubroom,
        kind=KIND_THEME_WEEK,
        title="Themenwoche Test",
        start_date=date(2027, 5, 17),
        end_date=date(2027, 5, 23),
        status=STATUS_COMPLETED,
    )

    assert advent in history_events_for_clubroom(clubroom, today=date(2027, 12, 27))
    assert advent not in history_events_for_clubroom(clubroom, today=date(2027, 12, 28))
    assert weekend in history_events_for_clubroom(clubroom, today=date(2027, 5, 3))
    assert weekend not in history_events_for_clubroom(clubroom, today=date(2027, 5, 4))
    assert theme_week in history_events_for_clubroom(clubroom, today=date(2027, 5, 24))
    assert theme_week not in history_events_for_clubroom(clubroom, today=date(2027, 5, 25))
    assert SurpriseEvent.objects.filter(pk=advent.pk).exists()


@override_settings(SURPRISE_GRACE_DAYS_ADVENT=0)
def test_grace_can_be_overridden_and_hides_the_day_after_end():
    clubroom, _, _ = make_room()
    event = SurpriseEvent.objects.create(
        clubroom=clubroom,
        kind=KIND_ADVENT,
        title="Adventskalender kurz",
        start_date=date(2027, 12, 1),
        end_date=date(2027, 12, 24),
        status=STATUS_COMPLETED,
    )
    assert grace_days_for_kind(KIND_ADVENT) == 0
    assert event in history_events_for_clubroom(clubroom, today=date(2027, 12, 24))
    assert event not in history_events_for_clubroom(clubroom, today=date(2027, 12, 25))


def test_history_view_marks_expired_event_and_hides_it_after_grace(client, monkeypatch):
    clubroom, anna, _ = make_room()
    event = SurpriseEvent.objects.create(
        clubroom=clubroom,
        kind=KIND_ADVENT,
        title="Adventskalender 2027",
        start_date=date(2027, 12, 1),
        end_date=date(2027, 12, 24),
        status=STATUS_COMPLETED,
    )
    client.force_login(anna)
    monkeypatch.setattr(timezone, "localdate", lambda *args, **kwargs: date(2027, 12, 27))
    body = client.get(reverse("calendar:surprises")).content.decode()
    assert "Vergangene Türchen" in body
    assert "Adventskalender 2027" in body
    assert "Vergangen" in body

    monkeypatch.setattr(timezone, "localdate", lambda *args, **kwargs: date(2027, 12, 28))
    body = client.get(reverse("calendar:surprises")).content.decode()
    assert "Adventskalender 2027" not in body
    assert "Vergangene Türchen werden nach kurzer Zeit ausgeblendet." in body
    assert SurpriseEvent.objects.filter(pk=event.pk).exists()


def test_lounge_announcement_pending_running_and_finished():
    clubroom, anna, _ = make_room()
    event = make_event(
        clubroom,
        start_date=SATURDAY,
        length=2,
        title="Wochenend-Überraschung: Erinnerung",
    )
    first = SurpriseDoor.objects.create(
        event=event,
        day=1,
        title="Verborgener Titel",
        content="Verborgener Inhalt",
        category="erinnerung",
    )
    second = SurpriseDoor.objects.create(
        event=event,
        day=2,
        title="Zweiter Titel",
        content="Zweiter Inhalt",
        category="erinnerung",
    )

    pending = lounge_announcement_state(clubroom, anna, today=SATURDAY)
    assert pending["state"] == "pending"
    assert pending["kind"] == KIND_WEEKEND
    assert pending["kind_label"] == "Wochenend-Überraschung"
    assert pending["door_day"] == 1
    assert pending["url"] == reverse("calendar:surprises")
    assert "title" not in pending
    assert "theme" not in pending
    assert "Verborgener Inhalt" not in str(pending)

    first.opened_at = timezone.now()
    first.opened_by = anna
    first.save(update_fields=["opened_at", "opened_by", "updated_at"])
    running = lounge_announcement_state(clubroom, anna, today=SATURDAY)
    assert running["state"] == "running"
    assert running["next_date"] == SUNDAY
    assert running["next_is_tomorrow"] is True

    second.skipped_at = timezone.now()
    second.skipped_by = anna
    second.save(update_fields=["skipped_at", "skipped_by", "updated_at"])
    finished = lounge_announcement_state(clubroom, anna, today=SATURDAY)
    assert finished["state"] == "running"
    assert finished["next_date"] is None
    assert finished["end_date"] == SUNDAY


def test_lounge_announcement_preview_day_before_only():
    clubroom, anna, _ = make_room()
    preview = lounge_announcement_state(clubroom, anna, today=date(2026, 12, 25))
    assert preview["state"] == "preview"
    assert preview["kind"] == KIND_WEEKEND
    assert preview["kind_label"] == "Wochenend-Überraschung"
    assert preview["starts_on"] == date(2026, 12, 26)
    assert "title" not in preview
    assert "theme" not in preview

    assert lounge_announcement_state(clubroom, anna, today=date(2026, 12, 27)) is None

    advent_preview = lounge_announcement_state(clubroom, anna, today=date(2027, 11, 30))
    assert advent_preview["state"] == "preview"
    assert advent_preview["kind"] == KIND_ADVENT
    assert advent_preview["kind_label"] == "Adventskalender"

    chosen_start = theme_week_start_for(clubroom, 2027, 1)
    assert chosen_start is not None
    theme_preview = lounge_announcement_state(
        clubroom, anna, today=chosen_start - timedelta(days=1)
    )
    assert theme_preview["state"] == "preview"
    assert theme_preview["kind"] == KIND_THEME_WEEK
    assert theme_preview["kind_label"] == "Themenwoche"
    assert "theme" not in theme_preview


def test_lounge_announcement_preview_requires_available_content():
    clubroom, anna, _ = make_room()
    SurprisePrompt.objects.all().delete()
    assert lounge_announcement_state(clubroom, anna, today=date(2026, 12, 25)) is None


def test_lounge_page_shows_pending_and_running_announcement(client, monkeypatch):
    clubroom, anna, _ = make_room()
    monkeypatch.setattr(timezone, "localdate", lambda *args, **kwargs: SATURDAY)
    event = make_event(clubroom, start_date=SATURDAY, length=2)
    door = SurpriseDoor.objects.create(
        event=event,
        day=1,
        title="Verborgener Titel",
        content="Verborgener Inhalt",
    )
    SurpriseDoor.objects.create(event=event, day=2, title="Zweiter Titel", content="Zweiter Inhalt")
    client.force_login(anna)
    response = client.get(reverse("lounge:index") + "?dismiss_action=1")
    assert response.status_code == 200
    body = response.content.decode()
    assert "surprise-lounge-banner--pending" in body
    assert "Ein Türchen wartet" in body
    assert "Türchen öffnen" in body
    assert reverse("calendar:surprises") in body
    assert "Verborgener Titel" not in body
    assert "Verborgener Inhalt" not in body

    door.opened_at = timezone.now()
    door.opened_by = anna
    door.save(update_fields=["opened_at", "opened_by", "updated_at"])
    body = client.get(reverse("lounge:index")).content.decode()
    assert "surprise-lounge-banner--running" in body
    assert "Nächstes Türchen morgen" in body
    assert "Türchen öffnen" not in body


def test_lounge_page_shows_preview_without_creating_event(client, monkeypatch):
    clubroom, anna, _ = make_room()
    monkeypatch.setattr(timezone, "localdate", lambda *args, **kwargs: date(2026, 12, 25))
    client.force_login(anna)
    response = client.get(reverse("lounge:index"))
    assert response.status_code == 200
    body = response.content.decode()
    assert "surprise-lounge-banner--preview" in body
    assert "Morgen wartet eine Überraschung" in body
    assert "Morgen beginnt die Wochenend-Überraschung." in body
    assert not SurpriseEvent.objects.filter(clubroom=clubroom).exists()


def test_lounge_announcement_hidden_for_paused_and_non_owner(client, monkeypatch):
    clubroom, anna, bea = make_room()
    monkeypatch.setattr(timezone, "localdate", lambda *args, **kwargs: SATURDAY)
    event = make_event(clubroom, start_date=SATURDAY, length=2)
    SurpriseDoor.objects.create(event=event, day=1, title="Titel", content="Inhalt")
    guest = User.objects.create_user(
        username="loungegast", email="loungegast@example.com", password="sehr-geheim-1234"
    )
    Membership.objects.create(clubroom=clubroom, user=guest, role=GUEST)
    SurprisePause.objects.create(clubroom=clubroom, user=bea)
    client.force_login(anna)
    body = client.get(reverse("lounge:index")).content.decode()
    assert "surprise-lounge-banner" not in body

    SurprisePause.objects.filter(clubroom=clubroom, user=bea).delete()
    client.force_login(guest)
    body = client.get(reverse("lounge:index")).content.decode()
    assert "lounge-surprise-announcement" not in body


def test_lounge_announcement_live_endpoint_ensures_and_renders_preview(client, monkeypatch):
    clubroom, anna, _ = make_room()
    monkeypatch.setattr(timezone, "localdate", lambda *args, **kwargs: date(2026, 12, 25))
    client.force_login(anna)
    response = client.get(reverse("calendar:surprise_announcement_live"))
    assert response.status_code == 200
    body = response.content.decode()
    assert "Morgen wartet eine Überraschung" in body
    assert "Morgen beginnt die Wochenend-Überraschung." in body
    assert reverse("calendar:surprise_announcement_live") in body
    assert not SurpriseEvent.objects.filter(clubroom=clubroom).exists()

    guest = User.objects.create_user(
        username="livegast", email="livegast@example.com", password="sehr-geheim-1234"
    )
    Membership.objects.create(clubroom=clubroom, user=guest, role=GUEST)
    client.force_login(guest)
    assert client.get(reverse("calendar:surprise_announcement_live")).status_code == 403


def test_next_action_does_not_duplicate_surprise_announcement():
    from apps.lounge.services import next_action

    clubroom, anna, _ = make_room()
    ensure_events_for_clubroom(clubroom, today=SATURDAY)
    action = next_action(clubroom=clubroom, user=anna, now=timezone.now())
    assert action["key"] != "surprise"


def test_theme_week_catches_up_within_chosen_week_and_beats_weekend():
    clubroom, _, _ = make_room()
    chosen_start = theme_week_start_for(clubroom, 2027, 1)
    assert chosen_start is not None
    wednesday = chosen_start + timedelta(days=2)
    result = ensure_events_for_clubroom(clubroom, today=wednesday)
    event = result["created"]
    assert event is not None
    assert event.kind == KIND_THEME_WEEK
    assert event.start_date == chosen_start
    assert event.end_date == chosen_start + timedelta(days=6)
    assert event.doors.count() == 7
    assert event.doors.get(day=1).is_available(wednesday)
    assert event.doors.get(day=3).is_available(wednesday)
    assert not event.doors.get(day=4).is_available(wednesday)
    assert event.doors.get(day=2).notified_at is None
    assert event.doors.get(day=3).notified_at is not None
    assert not SurpriseEvent.objects.filter(clubroom=clubroom, kind=KIND_WEEKEND).exists()

    second_room, _, _ = make_room(name="Samstag-Nachholraum")
    second_start = theme_week_start_for(second_room, 2027, 1)
    assert second_start is not None
    saturday = second_start + timedelta(days=5)
    catch_up = ensure_events_for_clubroom(second_room, today=saturday)["created"]
    assert catch_up is not None
    assert catch_up.kind == KIND_THEME_WEEK
    assert catch_up.start_date == second_start
    assert not SurpriseEvent.objects.filter(clubroom=second_room, kind=KIND_WEEKEND).exists()


def test_after_advent_timeline_grace_weekend_and_december_theme_pause():
    clubroom, anna, _ = make_room()
    legacy = SurpriseEvent.objects.create(
        clubroom=clubroom,
        kind=KIND_ADVENT,
        title="Adventskalender 2026",
        start_date=date(2026, 12, 1),
        end_date=date(2026, 12, 24),
        status=STATUS_ACTIVE,
        is_system=False,
    )
    result = ensure_events_for_clubroom(clubroom, today=date(2026, 12, 25))
    legacy.refresh_from_db()
    assert legacy.status == STATUS_COMPLETED
    assert result["created"] is None
    assert legacy in history_events_for_clubroom(clubroom, today=date(2026, 12, 27))
    assert legacy not in history_events_for_clubroom(clubroom, today=date(2026, 12, 28))
    preview = lounge_announcement_state(clubroom, anna, today=date(2026, 12, 25))
    assert preview["state"] == "preview"
    assert preview["kind"] == KIND_WEEKEND

    weekend = ensure_events_for_clubroom(clubroom, today=date(2026, 12, 26))["created"]
    assert weekend is not None
    assert weekend.kind == KIND_WEEKEND
    assert weekend.start_date == date(2026, 12, 26)
    assert weekend.end_date == date(2026, 12, 27)
    assert legacy in history_events_for_clubroom(clubroom, today=date(2026, 12, 26))

    after = ensure_events_for_clubroom(clubroom, today=date(2026, 12, 28))
    assert after["created"] is None
    weekend.refresh_from_db()
    assert weekend.status == STATUS_COMPLETED
    assert SurpriseEvent.objects.filter(clubroom=clubroom, kind=KIND_THEME_WEEK).count() == 0


def test_upcoming_content_gaps_warns_ahead_without_usage():
    clubroom, _, _ = make_room()
    SurprisePrompt.objects.all().delete()
    today = date(2027, 6, 1)
    gaps = upcoming_content_gaps(today=today)
    weekend_gaps = [
        gap for gap in gaps if gap["clubroom"].pk == clubroom.pk and gap["kind"] == KIND_WEEKEND
    ]
    assert weekend_gaps
    assert weekend_gaps[0]["needed"] == 2

    saturday = date(2027, 6, 5)
    category = weekend_category_for(clubroom, saturday)
    for index in range(2):
        SurprisePrompt.objects.create(
            family_key=f"familie-{index}",
            category=category,
            themes=["naehe"],
            title=f"Titel {index}",
            text=f"Eine ausreichend lange Aufgabe Nummer {index} für den Test.",
        )
    gaps = upcoming_content_gaps(today=today)
    assert not [
        gap for gap in gaps if gap["clubroom"].pk == clubroom.pk and gap["kind"] == KIND_WEEKEND
    ]
    assert ContentUsage.objects.count() == 0


class FakeProvider:
    name = "fake"
    model_name = "fake-model"

    def __init__(self, items):
        self.items = items

    def generate_json(self, *, system_prompt, user_prompt):
        return {"items": self.items}


def test_content_studio_adapter_validates_generates_and_publishes(monkeypatch):
    from apps.calendar.models import SurprisePrompt
    from apps.content_studio.registry import get_adapter

    adapter = get_adapter("calendar.surprise_prompt")
    clean = adapter.validate(
        {
            "family_key": "Meine Neue Familie",
            "category": "erinnerung",
            "themes": ["erinnerung"],
            "title": "Gemeinsame Erinnerung",
            "text": "Erinnert euch an einen kleinen Moment, der euch beiden gehört.",
        }
    )
    assert clean["family_key"] == "meine-neue-familie"
    assert clean["themes"] == ["erinnerung"]

    fallback = adapter.validate(
        {
            "category": "grenze",
            "title": "Kleine Grenze",
            "text": "Benennt eine kleine Grenze, nur so viel wie sich gut anfühlt.",
        }
    )
    assert fallback["themes"] == ["grenzen"]

    with pytest.raises(ValidationError):
        adapter.validate(
            {
                "category": "unbekannt",
                "title": "Titel",
                "text": "Eine ausreichend lange Aufgabe für den Test.",
            }
        )

    admin = User.objects.create_superuser(
        username="root", email="root@example.com", password="sehr-geheim-1234"
    )
    monkeypatch.setattr(
        "apps.content_studio.services.generation.get_provider",
        lambda: FakeProvider(
            [
                {
                    "family_key": "neue-familie",
                    "category": "erinnerung",
                    "themes": ["erinnerung"],
                    "title": "Neue Erinnerung",
                    "text": "Erinnert euch an einen kleinen Moment, der euch beiden gehört.",
                }
            ]
        ),
    )
    batch = generate_candidates(
        content_type="calendar.surprise_prompt",
        count=1,
        params={"category": "erinnerung"},
        actor=admin,
    )
    assert batch.created_count == 1
    draft = ContentDraft.objects.get()
    assert draft.status == "pending"
    approve_draft(draft=draft, actor=admin)
    assert SurprisePrompt.objects.filter(
        text="Erinnert euch an einen kleinen Moment, der euch beiden gehört."
    ).exists()
