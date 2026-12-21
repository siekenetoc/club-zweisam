import pytest
from django.urls import reverse

from apps.accounts.models import User
from apps.clubroom.models import ClubroomRolePermission, Membership
from apps.clubroom.permissions import GUEST
from apps.clubroom.services import create_clubroom

pytestmark = pytest.mark.django_db


def make_room():
    owner = User.objects.create_user(
        username="suche", email="suche@example.com", password="sehr-geheim-1234"
    )
    clubroom = create_clubroom(user=owner, name="Suchraum", safe_word="Anker")
    return clubroom, owner


def test_search_requires_login(client):
    assert client.get(reverse("search")).status_code == 302


def test_search_finds_ics_and_shows_link(client):
    clubroom, owner = make_room()
    client.force_login(owner)
    response = client.get(reverse("search"), {"q": "ics"})
    body = response.content.decode()
    assert response.status_code == 200
    assert "ICS-Kalender-Abo" in body
    assert 'href="/kalender/#abo"' in body
    assert "/kalender/#abo" in body


def test_search_empty_query_returns_quick_access(client):
    clubroom, owner = make_room()
    client.force_login(owner)
    response = client.get(reverse("search"))
    body = response.content.decode()
    assert response.status_code == 200
    assert "Schnellzugriff" in body
    assert "/kalender/#abo" in body


def test_search_is_case_and_accent_insensitive(client):
    clubroom, owner = make_room()
    client.force_login(owner)
    response = client.get(reverse("search"), {"q": "SEPAREE"})
    body = response.content.decode()
    assert response.status_code == 200
    assert "Séparée" in body
    assert 'href="/separee/"' in body


def test_search_hides_owner_only_tools_from_guest(client):
    clubroom, owner = make_room()
    guest = User.objects.create_user(
        username="gast-suche", email="gast-suche@example.com", password="sehr-geheim-1234"
    )
    Membership.objects.create(clubroom=clubroom, user=guest, role=GUEST)
    ClubroomRolePermission.objects.filter(clubroom=clubroom, role=GUEST, module="calendar").update(
        allowed=True
    )
    client.force_login(guest)
    response = client.get(reverse("search"), {"q": "ics"})
    body = response.content.decode()
    assert response.status_code == 200
    assert "ICS-Kalender-Abo" not in body
    assert "/kalender/#abo" not in body


def test_search_uses_new_rubric_groups(client):
    clubroom, owner = make_room()
    client.force_login(owner)
    deep_talk = client.get(reverse("search"), {"q": "deeptalk"}).content.decode()
    assert "Deep Talk" in deep_talk
    assert "Gespräch" in deep_talk
    datenight = client.get(reverse("search"), {"q": "datenight"}).content.decode()
    assert "DateNight" in datenight
    assert "Nähe" in datenight


def test_search_finds_surprises_via_advent_synonym(client):
    clubroom, owner = make_room()
    client.force_login(owner)
    response = client.get(reverse("search"), {"q": "Adventskalender"})
    body = response.content.decode()
    assert response.status_code == 200
    assert "Überraschungen" in body
    assert "/kalender/ueberraschungen/" in body
    assert "/kalender/adventskalender/" not in body


def test_search_entrypoint_is_in_header(client):
    clubroom, owner = make_room()
    client.force_login(owner)
    response = client.get(reverse("lounge:index"))
    body = response.content.decode()
    assert response.status_code == 200
    assert 'aria-label="App durchsuchen"' in body
    assert "appSearch('/suche/')" in body
    assert 'x-teleport="body"' in body
