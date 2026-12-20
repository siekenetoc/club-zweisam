import pytest
from django.core import mail
from django.urls import reverse

from apps.accounts.models import User
from apps.clubroom.models import Membership
from apps.clubroom.permissions import OWNER
from apps.clubroom.services import create_clubroom
from apps.feed.models import (
    DELIVERY_GROUP,
    EVENT_CHECKIN_CREATED,
    EVENT_CHOICES,
    PROVIDER_TELEGRAM,
    Notification,
    NotificationChannel,
    NotificationPreference,
    PersonalNotificationChannel,
)
from apps.feed.routing import EVENT_CATEGORY_BY_TYPE
from apps.feed.services import record_event, unseen_notifications

pytestmark = pytest.mark.django_db


def make_room():
    anna = User.objects.create_user(
        username="anna", email="anna@example.com", password="sehr-geheim-1234"
    )
    bea = User.objects.create_user(
        username="bea", email="bea@example.com", password="sehr-geheim-1234"
    )
    clubroom = create_clubroom(user=anna, name="Gruppe", safe_word="Anker")
    Membership.objects.create(clubroom=clubroom, user=bea, role=OWNER)
    return clubroom, anna, bea


def make_group_channel(clubroom, target="-1001234567890", categories=None, enabled=True):
    channel = NotificationChannel.objects.create(
        clubroom=clubroom,
        provider=PROVIDER_TELEGRAM,
        delivery_mode=DELIVERY_GROUP,
        label="Club2sam-Gruppe",
        is_enabled=enabled,
        event_categories=categories or [],
    )
    channel.set_config({"bot_token": "group-token", "default_target": target})
    channel.save()
    return channel


def make_personal_channel(user, target="42", label="Privat"):
    channel = PersonalNotificationChannel.objects.create(
        user=user, provider=PROVIDER_TELEGRAM, label=label, is_enabled=True
    )
    channel.set_config({"bot_token": "personal-token", "default_target": target})
    channel.save()
    return channel


def test_every_event_has_a_group_category():
    assert {event_type for event_type, _ in EVENT_CHOICES} == set(EVENT_CATEGORY_BY_TYPE)


def test_group_route_sends_once_and_email_fallback_is_additional(
    monkeypatch, django_capture_on_commit_callbacks
):
    clubroom, anna, bea = make_room()
    make_group_channel(clubroom)
    make_personal_channel(bea)
    bea.shared_email_fallback = True
    bea.save(update_fields=["shared_email_fallback"])
    calls = []
    monkeypatch.setattr("apps.feed.delivery._http_json", lambda *args, **kwargs: calls.append(args))
    mail.outbox.clear()

    with django_capture_on_commit_callbacks(execute=True):
        record_event(
            clubroom=clubroom,
            event_type=EVENT_CHECKIN_CREATED,
            actor=anna,
        )

    assert len(calls) == 1
    assert calls[0][2]["chat_id"] == "-1001234567890"
    assert "checkin" not in calls[0][2]["text"].lower()
    assert len(mail.outbox) == 1
    assert mail.outbox[0].to == ["bea@example.com"]
    assert "zuletzt" not in mail.outbox[0].body.lower()


def test_no_group_uses_personal_telegram_and_additional_email(
    monkeypatch, django_capture_on_commit_callbacks
):
    clubroom, anna, bea = make_room()
    make_personal_channel(bea)
    bea.shared_email_fallback = True
    bea.save(update_fields=["shared_email_fallback"])
    calls = []
    monkeypatch.setattr("apps.feed.delivery._http_json", lambda *args, **kwargs: calls.append(args))
    mail.outbox.clear()

    with django_capture_on_commit_callbacks(execute=True):
        record_event(
            clubroom=clubroom,
            event_type=EVENT_CHECKIN_CREATED,
            actor=anna,
        )

    assert len(calls) == 1
    assert calls[0][2]["chat_id"] == "42"
    assert len(mail.outbox) == 1
    assert mail.outbox[0].to == ["bea@example.com"]


def test_disabled_group_category_uses_personal_telegram_fallback(
    monkeypatch, django_capture_on_commit_callbacks
):
    clubroom, anna, bea = make_room()
    make_group_channel(clubroom, categories=["sicherheit"])
    make_personal_channel(bea)
    bea.shared_email_fallback = True
    bea.save(update_fields=["shared_email_fallback"])
    calls = []
    monkeypatch.setattr("apps.feed.delivery._http_json", lambda *args, **kwargs: calls.append(args))
    mail.outbox.clear()

    with django_capture_on_commit_callbacks(execute=True):
        record_event(
            clubroom=clubroom,
            event_type=EVENT_CHECKIN_CREATED,
            actor=anna,
        )

    assert len(calls) == 1
    assert calls[0][2]["chat_id"] == "42"
    assert len(mail.outbox) == 1


def test_email_fallback_works_without_telegram_path(
    django_capture_on_commit_callbacks,
):
    clubroom, anna, bea = make_room()
    bea.shared_email_fallback = True
    bea.save(update_fields=["shared_email_fallback"])
    mail.outbox.clear()

    with django_capture_on_commit_callbacks(execute=True):
        record_event(
            clubroom=clubroom,
            event_type=EVENT_CHECKIN_CREATED,
            actor=anna,
        )

    assert len(mail.outbox) == 1
    assert mail.outbox[0].to == ["bea@example.com"]


def test_email_fallback_does_not_duplicate_normal_email(
    monkeypatch, django_capture_on_commit_callbacks
):
    clubroom, anna, bea = make_room()
    make_personal_channel(bea)
    NotificationPreference.objects.create(
        user=bea,
        clubroom=clubroom,
        event_type=EVENT_CHECKIN_CREATED,
        channel="email",
        enabled=True,
    )
    bea.shared_email_fallback = True
    bea.save(update_fields=["shared_email_fallback"])
    calls = []
    monkeypatch.setattr("apps.feed.delivery._http_json", lambda *args, **kwargs: calls.append(args))
    mail.outbox.clear()

    with django_capture_on_commit_callbacks(execute=True):
        record_event(
            clubroom=clubroom,
            event_type=EVENT_CHECKIN_CREATED,
            actor=anna,
        )

    assert len(calls) == 1
    assert len(mail.outbox) == 1


def test_group_sends_actor_action_but_actor_gets_no_fallback_email(
    monkeypatch, django_capture_on_commit_callbacks
):
    clubroom, anna, bea = make_room()
    make_group_channel(clubroom)
    bea.shared_email_fallback = True
    bea.save(update_fields=["shared_email_fallback"])
    calls = []
    monkeypatch.setattr("apps.feed.delivery._http_json", lambda *args, **kwargs: calls.append(args))
    mail.outbox.clear()

    with django_capture_on_commit_callbacks(execute=True):
        record_event(
            clubroom=clubroom,
            event_type=EVENT_CHECKIN_CREATED,
            actor=bea,
        )

    assert len(calls) == 1
    assert calls[0][2]["chat_id"] == "-1001234567890"
    assert mail.outbox == []


def test_inapp_suppression_does_not_block_email_fallback(
    django_capture_on_commit_callbacks,
):
    clubroom, anna, bea = make_room()
    NotificationPreference.objects.create(
        user=bea,
        clubroom=clubroom,
        event_type=EVENT_CHECKIN_CREATED,
        channel="inapp",
        enabled=False,
    )
    bea.shared_email_fallback = True
    bea.save(update_fields=["shared_email_fallback"])
    mail.outbox.clear()

    with django_capture_on_commit_callbacks(execute=True):
        record_event(
            clubroom=clubroom,
            event_type=EVENT_CHECKIN_CREATED,
            actor=anna,
        )

    assert len(mail.outbox) == 1
    assert mail.outbox[0].to == ["bea@example.com"]
    notification = Notification.objects.get(user=bea)
    assert notification.inapp_suppressed is True
    assert list(unseen_notifications(bea)) == []


def test_group_channel_requires_negative_target_for_owner(monkeypatch, client):
    clubroom, anna, _ = make_room()
    channel = make_group_channel(clubroom, target="-1001234567890")
    client.force_login(anna)
    response = client.post(
        reverse("clubroom:settings"),
        {
            "action": "telegram_group_save",
            "default_target": "-1009999999999",
            "is_enabled": "on",
            "event_categories": ["alltag", "naehe"],
        },
    )
    assert response.status_code == 302
    channel.refresh_from_db()
    assert channel.get_config()["default_target"] == "-1009999999999"
    assert channel.get_config()["bot_token"] == "group-token"
    assert channel.event_categories == ["alltag", "naehe"]

    response = client.post(
        reverse("clubroom:settings"),
        {
            "action": "telegram_group_save",
            "default_target": "123",
            "is_enabled": "on",
            "event_categories": ["alltag"],
        },
    )
    assert response.status_code == 200
    channel.refresh_from_db()
    assert channel.get_config()["default_target"] == "-1009999999999"


def test_owner_can_convert_existing_telegram_channel_to_group(client):
    clubroom, anna, _ = make_room()
    channel = NotificationChannel.objects.create(
        clubroom=clubroom,
        provider=PROVIDER_TELEGRAM,
        label="Vorhandener Bot",
        is_enabled=True,
    )
    channel.set_config({"bot_token": "existing-token", "default_target": "42"})
    channel.save()
    client.force_login(anna)
    body = client.get(reverse("clubroom:settings")).content.decode()
    assert "telegram_group_save" in body
    assert "existing-token" not in body
    response = client.post(
        reverse("clubroom:settings"),
        {
            "action": "telegram_group_save",
            "default_target": "-1005555555555",
            "is_enabled": "on",
            "event_categories": ["alltag"],
        },
    )
    assert response.status_code == 302
    channel.refresh_from_db()
    assert channel.delivery_mode == DELIVERY_GROUP
    assert channel.get_config()["bot_token"] == "existing-token"
    assert channel.get_config()["default_target"] == "-1005555555555"


def test_owner_can_discover_only_groups(monkeypatch, client):
    clubroom, anna, _ = make_room()
    make_group_channel(clubroom)
    client.force_login(anna)
    monkeypatch.setattr(
        "apps.clubroom.views.discover_chats",
        lambda token: [
            {"id": -1001, "type": "supergroup", "title": "Dyade", "username": "dyade"},
            {"id": 42, "type": "private", "title": "Privat", "username": ""},
        ],
    )
    response = client.post(reverse("clubroom:settings"), {"action": "telegram_group_discover"})
    body = response.content.decode()
    assert response.status_code == 200
    assert "Dyade" in body
    assert "Privat" not in body
    assert "group-token" not in body


def test_owner_can_send_group_test_and_profile_filters_group(monkeypatch, client):
    clubroom, anna, _ = make_room()
    make_group_channel(clubroom)
    client.force_login(anna)
    monkeypatch.setattr("apps.clubroom.views.send_via_channel", lambda *args: True)
    response = client.post(reverse("clubroom:settings"), {"action": "telegram_group_test"})
    assert response.status_code == 302
    profile = client.get(reverse("accounts:profile")).content.decode()
    assert "Club2sam-Gruppe" not in profile


def test_shared_email_fallback_profile_toggle(client):
    clubroom, anna, _ = make_room()
    client.force_login(anna)
    response = client.post(
        reverse("accounts:profile"),
        {"action": "shared_email_fallback_save", "shared_email_fallback": "on"},
    )
    assert response.status_code == 302
    anna.refresh_from_db()
    assert anna.shared_email_fallback is True
    response = client.post(
        reverse("accounts:profile"),
        {"action": "shared_email_fallback_save"},
    )
    anna.refresh_from_db()
    assert anna.shared_email_fallback is False
