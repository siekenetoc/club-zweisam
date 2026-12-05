from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import User
from apps.calendar.models import STATUS_ACCEPTED, DateNight
from apps.clubroom.models import Membership
from apps.clubroom.permissions import GUEST, OWNER
from apps.clubroom.services import create_clubroom
from apps.deep_talk.models import TalkNote, TalkSession
from apps.insights.models import STATUS_PRIVATE, STATUS_SHARED, Insight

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


def test_lounge_summary_cards_show_visible_content(client):
    clubroom, anna, bea = make_room()
    shared = Insight.objects.create(
        clubroom=clubroom,
        author=bea,
        title="Wichtige Erkenntnis",
        body="Wir brauchen nach der Arbeit etwas Ruhe.",
        status=STATUS_SHARED,
    )
    private_partner = Insight.objects.create(
        clubroom=clubroom,
        author=bea,
        title="Nur für Bea",
        body="Das darf Anna nicht sehen.",
        status=STATUS_PRIVATE,
    )
    session = TalkSession.objects.create(
        clubroom=clubroom,
        mode="talk",
        started_by=bea,
        ended_at=timezone.now(),
    )
    TalkNote.objects.create(
        session=session,
        author=bea,
        text="Wir wollen öfter offen miteinander sprechen.",
    )
    DateNight.objects.create(
        clubroom=clubroom,
        proposed_by=bea,
        scheduled_for=timezone.now() + timedelta(days=2),
        motto="Kinoabend",
        status=STATUS_ACCEPTED,
    )
    client.force_login(anna)
    response = client.get(reverse("lounge:index"))
    body = response.content.decode()
    assert response.status_code == 200
    assert "Wichtige Erkenntnis" in body
    assert shared.body in body
    assert "Wir wollen öfter offen miteinander sprechen." in body
    assert "Kinoabend" in body
    assert "Für euch im Blick" in body
    assert private_partner.title not in body


def test_lounge_summary_shows_own_private_insight(client):
    clubroom, anna, bea = make_room()
    insight = Insight.objects.create(
        clubroom=clubroom,
        author=anna,
        title="Mein eigener Gedanke",
        body="Das ist nur für mich.",
        status=STATUS_PRIVATE,
    )
    client.force_login(anna)
    body = client.get(reverse("lounge:index")).content.decode()
    assert insight.title in body
    assert insight.body in body


def test_lounge_summary_hidden_for_guest(client):
    clubroom, anna, bea = make_room()
    Insight.objects.create(
        clubroom=clubroom,
        author=bea,
        title="Nicht für Gäste",
        body="Privater Inhalt",
        status=STATUS_SHARED,
    )
    guest = User.objects.create_user(
        username="gast", email="gast@example.com", password="sehr-geheim-1234"
    )
    Membership.objects.create(clubroom=clubroom, user=guest, role=GUEST)
    client.force_login(guest)
    body = client.get(reverse("lounge:index")).content.decode()
    assert "Nicht für Gäste" not in body
    assert "Für euch im Blick" not in body


def test_lounge_no_longer_contains_profile_configuration(client):
    clubroom, anna, bea = make_room()
    client.force_login(anna)
    body = client.get(reverse("lounge:index")).content.decode()
    assert 'id="shield-settings-pin"' not in body
    assert "Push-Benachrichtigungen" not in body
    assert "Konto & Daten" not in body
    profile = client.get(reverse("accounts:profile")).content.decode()
    assert 'id="shield-settings-pin"' in profile
    assert "Portal-Push-Kanäle" in profile
    assert "Safe Mode & letzte Ereignisse" in profile
