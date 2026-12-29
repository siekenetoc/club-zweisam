from datetime import timedelta

import pytest
from django.db import connection
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import User
from apps.clubroom.models import Membership
from apps.clubroom.permissions import GUEST, OWNER
from apps.clubroom.services import create_clubroom
from apps.lounge.models import CheckIn
from apps.messaging.models import KIND_SYSTEM, Message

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


def test_mood_dashboard_accepts_time_filters(client):
    clubroom, anna, bea = make_room()
    CheckIn.objects.create(clubroom=clubroom, user=anna, mood=4, energy=3, closeness=5)
    CheckIn.objects.create(clubroom=clubroom, user=bea, mood=2, energy=5, closeness=3)
    client.force_login(anna)
    response = client.get(reverse("mood"), {"tage": 7})
    assert response.status_code == 200
    content = response.content.decode()
    assert "Stimmungsverlauf" in content
    assert response.context["days"] == 7
    assert [panel["key"] for panel in response.context["panels"]] == [
        "mood",
        "energy",
        "closeness",
    ]
    assert all(len(panel["series"]) == 2 for panel in response.context["panels"])
    assert all(panel["has_data"] for panel in response.context["panels"])
    assert "Energie" in content
    assert "Nähe" in content
    assert "Skala: 1 = sehr schlecht, 5 = sehr gut." in content
    assert {stat["label"] for stat in response.context["people"][0]["metric_stats"]} == {
        "Stimmung",
        "Energie",
        "Nähe",
    }


def test_barometer_shows_partner_latest_checkin_with_time_and_values(client):
    clubroom, anna, bea = make_room()
    check_in = CheckIn.objects.create(clubroom=clubroom, user=anna, mood=4, energy=3, closeness=5)
    client.force_login(bea)
    response = client.get(reverse("lounge:index"))
    assert response.status_code == 200
    row = next(item for item in response.context["barometer"]["per_user"] if item["user"] == anna)
    assert row["latest"] == check_in
    assert row["latest_label"].startswith("Heute,")
    assert row["checked_in_today"] is True
    assert (row["latest"].mood, row["latest"].energy, row["latest"].closeness) == (4, 3, 5)
    content = response.content.decode()
    assert "Letzte Check-ins" in content
    assert "Mit Uhrzeit und aktuellen Werten" in content
    assert row["latest_label"] in content
    assert "Stimmung" in content
    assert ">4<span" in content
    assert ">3<span" in content
    assert ">5<span" in content


def test_barometer_uses_date_for_older_partner_checkin(client):
    clubroom, anna, bea = make_room()
    check_in = CheckIn.objects.create(clubroom=clubroom, user=anna, mood=2, energy=4, closeness=3)
    old_stamp = timezone.now() - timedelta(days=4)
    CheckIn.objects.filter(pk=check_in.pk).update(
        created_at=old_stamp, date=timezone.localdate(old_stamp)
    )
    client.force_login(bea)
    response = client.get(reverse("lounge:index"))
    row = next(item for item in response.context["barometer"]["per_user"] if item["user"] == anna)
    assert row["latest_label"] == f"{timezone.localtime(old_stamp):%d.%m.%Y, %H:%M} Uhr"
    assert row["checked_in_today"] is False


def test_checkin_form_explains_mood_scale(client):
    clubroom, anna, bea = make_room()
    client.force_login(anna)
    response = client.get(reverse("lounge:index"))
    assert response.status_code == 200
    assert "1 = sehr schlecht bis 5 = sehr gut" in response.content.decode()


def test_messages_are_encrypted_and_only_for_owners(client):
    clubroom, anna, bea = make_room()
    client.force_login(anna)
    response = client.post(reverse("messaging:index"), {"body": "Nur für uns"})
    assert response.status_code == 302
    message = Message.objects.get()
    with connection.cursor() as cursor:
        cursor.execute("SELECT body FROM messaging_message WHERE id = %s", [message.pk])
        stored = cursor.fetchone()[0]
    assert stored.startswith("enc:v1:")
    assert "Nur für uns" not in stored

    client.force_login(bea)
    assert "Nur für uns" in client.get(reverse("messaging:index")).content.decode()
    guest = User.objects.create_user(
        username="gast", email="gast@example.com", password="sehr-geheim-1234"
    )
    Membership.objects.create(clubroom=clubroom, user=guest, role=GUEST)
    client.force_login(guest)
    assert client.get(reverse("messaging:index")).status_code == 403


def test_existing_owner_gets_new_modules_from_role_defaults(client):
    clubroom, anna, _ = make_room()
    membership = Membership.objects.get(clubroom=clubroom, user=anna)
    membership.module_permissions = {}
    membership.save(update_fields=["module_permissions"])
    assert membership.has_module_access("messages")
    client.force_login(anna)
    response = client.get(reverse("clubroom:home"))
    assert response.context["nav_modules"]["messages"] is True
    assert "Chat" in response.content.decode()


def test_unread_message_badge_context(client):
    clubroom, anna, bea = make_room()
    Message.objects.create(clubroom=clubroom, sender=bea, body="Hallo")
    client.force_login(anna)
    response = client.get(reverse("clubroom:home"))
    assert response.context["nav_unread_messages"] == 1
    assert "Chat" in response.content.decode()
    client.get(reverse("messaging:index"))
    response = client.get(reverse("clubroom:home"))
    assert response.context["nav_unread_messages"] == 0


def test_quick_message(client):
    clubroom, anna, bea = make_room()
    client.force_login(anna)
    response = client.post(reverse("messaging:quick"), {"quick_key": "herz"})
    assert response.status_code == 302
    message = Message.objects.get()
    assert message.kind == "quick"
    assert message.quick_key == "herz"
    client.force_login(bea)
    content = client.get(reverse("messaging:index")).content.decode()
    assert 'aria-label="Herz"' in content
    assert "messaging/_quick_icon" not in content


def test_chat_shows_partner_and_system_messages_are_protected(client):
    clubroom, anna, bea = make_room()
    system = Message.objects.create(
        clubroom=clubroom,
        sender=bea,
        kind=KIND_SYSTEM,
        body="DateNight bestätigt.",
    )
    client.force_login(anna)
    response = client.get(reverse("messaging:index"))
    assert response.context["partner"].user == bea
    content = response.content.decode()
    assert "DateNight bestätigt." in content
    assert "Kurzsignale" in content
    assert ">Vollbild</span>" in content
    assert "chat-fullscreen" in content
    assert client.post(reverse("messaging:delete", kwargs={"pk": system.pk})).status_code == 404
