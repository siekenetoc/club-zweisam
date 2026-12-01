from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import User
from apps.calendar.models import CalendarEntry
from apps.capsules.models import (
    CONDITION_AFTER_CONFLICT,
    CONDITION_CHECKIN_LOW,
    CONDITION_MANUAL,
    UNLOCK_CONDITION,
    TimeCapsule,
)
from apps.capsules.services import (
    create_capsule,
    mark_condition_met,
    notify_due_capsules,
    open_capsule,
    revoke_capsule,
    toggle_capsule_condition_opt_in,
)
from apps.clubroom.models import Membership
from apps.clubroom.permissions import OWNER
from apps.clubroom.services import create_clubroom
from apps.feed.models import EVENT_CAPSULE_READY, FeedEvent
from apps.lounge.models import WeeklyReviewOptIn
from apps.lounge.services import next_action
from apps.moments.models import DailyChoice, sync_prompt_for
from apps.moments.museum import weekly_museum

pytestmark = pytest.mark.django_db


def make_room():
    anna = User.objects.create_user(
        username="anna", email="anna@example.com", password="sehr-geheim-1234"
    )
    bea = User.objects.create_user(
        username="bea", email="bea@example.com", password="sehr-geheim-1234"
    )
    clubroom = create_clubroom(user=anna, name="Unser Raum", safe_word="Anker")
    Membership.objects.create(clubroom=clubroom, user=bea, role=OWNER)
    return clubroom, anna, bea


def test_capsule_is_sealed_and_opens_only_after_date(client):
    clubroom, anna, bea = make_room()
    capsule = create_capsule(
        clubroom=clubroom,
        author=anna,
        recipient=bea,
        kind="letter",
        content="Dieser Inhalt darf noch nicht sichtbar sein.",
        unlock_at=timezone.now() + timedelta(days=2),
        reason="Öffne, wenn du mich vermisst.",
    )
    client.force_login(bea)
    response = client.get(reverse("capsules:index"))
    assert response.status_code == 200
    assert "Dieser Inhalt darf noch nicht sichtbar sein." not in response.content.decode()
    assert "versiegelt" in response.content.decode()
    response = client.post(reverse("capsules:open", kwargs={"pk": capsule.pk}))
    assert response.status_code == 302
    capsule.refresh_from_db()
    assert capsule.opened_at is None

    TimeCapsule.objects.filter(pk=capsule.pk).update(
        unlock_at=timezone.now() - timedelta(minutes=1)
    )
    response = client.post(reverse("capsules:open", kwargs={"pk": capsule.pk}))
    assert response.status_code == 302
    capsule.refresh_from_db()
    assert capsule.opened_at is not None
    assert (
        "Dieser Inhalt darf noch nicht sichtbar sein."
        in client.get(reverse("capsules:index")).content.decode()
    )


def test_capsule_author_can_revoke_before_opening():
    clubroom, anna, bea = make_room()
    capsule = create_capsule(
        clubroom=clubroom,
        author=anna,
        recipient=bea,
        kind="note",
        content="Nicht mehr relevant",
        unlock_at=timezone.now() + timedelta(days=1),
    )
    revoke_capsule(capsule=capsule, user=anna)
    capsule.refresh_from_db()
    assert capsule.revoked_at is not None


def test_sync_choice_reveals_for_both(client):
    clubroom, anna, bea = make_room()
    day = timezone.localdate()
    prompt = sync_prompt_for(day, clubroom)
    assert prompt is not None

    client.force_login(anna)
    response = client.post(reverse("moments:sync"), {"choice": "a"})
    assert response.status_code == 302
    assert DailyChoice.objects.get(user=anna).choice == "a"

    client.force_login(bea)
    client.post(reverse("moments:sync"), {"choice": "a"})
    response = client.get(reverse("moments:index"))
    assert response.context["sync_reveal"] is True
    assert prompt.option_a in response.content.decode()


def test_conductor_prioritizes_openable_capsule_and_can_be_dismissed(client):
    clubroom, anna, bea = make_room()
    create_capsule(
        clubroom=clubroom,
        author=anna,
        recipient=bea,
        kind="letter",
        content="Hallo Zukunft",
        unlock_at=timezone.now() + timedelta(days=5),
    )
    TimeCapsule.objects.update(unlock_at=timezone.now() - timedelta(minutes=1))
    action = next_action(clubroom=clubroom, user=bea)
    assert action["key"] == "capsule"

    client.force_login(bea)
    response = client.get(reverse("lounge:index"))
    assert response.context["conductor"]["key"] == "capsule"
    response = client.get(reverse("lounge:index"), {"dismiss_action": "1"})
    assert response.context["conductor"] is None


def test_museum_is_opt_in_and_aggregates_without_secret_content():
    clubroom, anna, bea = make_room()
    User.objects.get(pk=anna.pk)
    WeeklyReviewOptIn.objects.create(clubroom=clubroom, user=anna)
    CalendarEntry.objects.create(
        clubroom=clubroom,
        created_by=anna,
        title="Waldspaziergang",
        start_at=timezone.now() - timedelta(days=1),
        end_at=timezone.now() - timedelta(days=1) + timedelta(hours=1),
    )
    museum = weekly_museum(clubroom, anna)
    assert museum["pitches"]
    assert museum["check_in_count"] == 0


def test_capsule_ready_notification_is_sent_once():
    clubroom, anna, bea = make_room()
    capsule = create_capsule(
        clubroom=clubroom,
        author=anna,
        recipient=bea,
        kind="letter",
        content="Jetzt darfst du lesen.",
        unlock_at=timezone.now() + timedelta(days=1),
    )
    TimeCapsule.objects.filter(pk=capsule.pk).update(
        unlock_at=timezone.now() - timedelta(minutes=1)
    )
    assert notify_due_capsules(clubroom=clubroom) == 1
    assert notify_due_capsules(clubroom=clubroom) == 0
    assert FeedEvent.objects.filter(clubroom=clubroom, event_type=EVENT_CAPSULE_READY).count() == 1


def test_lounge_shows_prominent_next_capsule_countdown(client):
    clubroom, anna, bea = make_room()
    create_capsule(
        clubroom=clubroom,
        author=anna,
        recipient=bea,
        kind="letter",
        content="Noch nicht",
        unlock_at=timezone.now() + timedelta(days=4),
    )
    client.force_login(bea)
    response = client.get(reverse("lounge:index"))
    assert response.context["next_capsule"] is not None
    assert response.context["capsule_countdown"]["days"] >= 3
    assert "Zeitkapsel wartet" in response.content.decode()


def test_manual_condition_capsule_opens_without_override():
    clubroom, anna, bea = make_room()
    capsule = create_capsule(
        clubroom=clubroom,
        author=anna,
        recipient=bea,
        kind="note",
        content="Für den Moment, in dem du bereit bist.",
        unlock_mode=UNLOCK_CONDITION,
        condition_type=CONDITION_MANUAL,
    )
    assert capsule.is_openable
    open_capsule(capsule=capsule, user=bea)
    capsule.refresh_from_db()
    assert capsule.opened_at is not None
    assert capsule.open_reason == "condition"


def test_checkin_condition_requires_opt_in_and_threshold():
    clubroom, anna, bea = make_room()
    capsule = create_capsule(
        clubroom=clubroom,
        author=anna,
        recipient=bea,
        kind="note",
        content="Für einen leisen Moment.",
        unlock_mode=UNLOCK_CONDITION,
        condition_type=CONDITION_CHECKIN_LOW,
        condition_threshold=2,
    )
    assert (
        mark_condition_met(
            clubroom=clubroom, user=bea, condition_type=CONDITION_CHECKIN_LOW, value=1
        )
        == 0
    )
    toggle_capsule_condition_opt_in(clubroom=clubroom, user=bea, enabled=True)
    assert (
        mark_condition_met(
            clubroom=clubroom, user=bea, condition_type=CONDITION_CHECKIN_LOW, value=4
        )
        == 0
    )
    assert (
        mark_condition_met(
            clubroom=clubroom, user=bea, condition_type=CONDITION_CHECKIN_LOW, value=1
        )
        == 1
    )
    capsule.refresh_from_db()
    assert capsule.condition_met_at is not None


def test_after_conflict_condition_is_set_on_repair_end():
    clubroom, anna, bea = make_room()
    from apps.deep_talk.models import MODE_REPAIR
    from apps.deep_talk.services import end_session, start_session

    capsule = create_capsule(
        clubroom=clubroom,
        author=anna,
        recipient=bea,
        kind="letter",
        content="Nach einem geklärten Konflikt.",
        unlock_mode=UNLOCK_CONDITION,
        condition_type=CONDITION_AFTER_CONFLICT,
    )
    toggle_capsule_condition_opt_in(clubroom=clubroom, user=bea, enabled=True)
    session = start_session(clubroom=clubroom, user=anna, mode=MODE_REPAIR)
    end_session(session=session, user=anna)
    capsule.refresh_from_db()
    assert capsule.condition_met_at is not None


def test_conditional_capsule_page_allows_override_without_showing_content(client):
    clubroom, anna, bea = make_room()
    capsule = create_capsule(
        clubroom=clubroom,
        author=anna,
        recipient=bea,
        kind="letter",
        content="Nur wenn du bereit bist.",
        unlock_mode=UNLOCK_CONDITION,
        condition_type=CONDITION_CHECKIN_LOW,
        condition_threshold=1,
    )
    client.force_login(bea)
    content = client.get(reverse("capsules:index")).content.decode()
    assert "Nur wenn du bereit bist." not in content
    assert "Wartet auf einen Moment" in content
    response = client.post(reverse("capsules:open", kwargs={"pk": capsule.pk}), {"override": "1"})
    assert response.status_code == 302
    capsule.refresh_from_db()
    assert capsule.opened_at is not None
    assert capsule.open_reason == "override"
