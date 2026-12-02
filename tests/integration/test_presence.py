from datetime import timedelta

import pytest
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import User
from apps.clubroom.models import Membership
from apps.clubroom.permissions import OWNER
from apps.clubroom.services import create_clubroom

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


def set_active(user, *, seconds_ago=0, safe_mode=False):
    user.relationship_active_at = timezone.now() - timedelta(seconds=seconds_ago)
    user.is_safe_mode_active = safe_mode
    user.save(update_fields=["relationship_active_at", "is_safe_mode_active"])


def test_relationship_page_marks_activity(client):
    _clubroom, anna, _bea = make_room()
    client.force_login(anna)

    response = client.get(reverse("lounge:index"))

    assert response.status_code == 200
    anna.refresh_from_db()
    assert anna.relationship_active_at is not None


def test_live_poll_does_not_mark_activity(client):
    _clubroom, anna, _bea = make_room()
    client.force_login(anna)

    client.get(reverse("core:header_live"), HTTP_HX_REQUEST="true")

    anna.refresh_from_db()
    assert anna.relationship_active_at is None


def test_crisis_page_does_not_mark_activity(client):
    _clubroom, anna, _bea = make_room()
    client.force_login(anna)

    response = client.get(reverse("crisis:index"))

    assert response.status_code == 200
    anna.refresh_from_db()
    assert anna.relationship_active_at is None


def test_partner_presence_renders_glowing_logo_and_name(client):
    _clubroom, anna, bea = make_room()
    set_active(bea)
    client.force_login(anna)

    response = client.get(reverse("clubroom:home"))
    content = response.content.decode()

    assert response.context["partner_presence"]["active"] is True
    assert bea.display_label in content
    assert "arbeitet an eurer Beziehung" in content
    assert "partner-presence" in content
    assert 'id="partner-presence-slot-mobile"' in content
    assert 'class="live-dot"' in content


def test_partner_presence_hidden_in_safe_mode(client):
    _clubroom, anna, bea = make_room()
    set_active(bea, safe_mode=True)
    client.force_login(anna)

    response = client.get(reverse("clubroom:home"))

    assert response.context["partner_presence"]["active"] is False
    assert "arbeitet an eurer Beziehung" not in response.content.decode()


def test_partner_presence_expires(client):
    _clubroom, anna, bea = make_room()
    set_active(bea, seconds_ago=200)
    client.force_login(anna)

    response = client.get(reverse("clubroom:home"))

    assert response.context["partner_presence"]["active"] is False


def test_header_live_updates_presence(client):
    _clubroom, anna, bea = make_room()
    set_active(bea)
    client.force_login(anna)

    response = client.get(reverse("core:header_live"))
    content = response.content.decode()

    assert response.status_code == 200
    assert bea.display_label in content
    assert "arbeitet an eurer Beziehung" in content


def test_logout_clears_presence_and_live_header(client):
    _clubroom, anna, bea = make_room()
    set_active(bea)
    client.force_login(anna)
    active = client.get(reverse("core:header_live"))
    assert bea.display_label in active.content.decode()
    version = active.context["live_version"]

    bea_client = Client()
    bea_client.force_login(bea)
    bea_client.post(reverse("accounts:logout"))

    bea.refresh_from_db()
    assert bea.relationship_active_at is None
    cleared = client.get(reverse("core:header_live"), {"v": version})
    assert cleared.status_code == 200
    content = cleared.content.decode()
    assert 'class="partner-presence"' not in content
    assert "arbeitet an eurer Beziehung" not in content


def test_htmx_post_action_marks_activity(client):
    _clubroom, anna, _bea = make_room()
    client.force_login(anna)

    response = client.post(
        reverse("moments:answer"),
        {"answer": "Heute"},
        HTTP_HX_REQUEST="true",
    )

    assert response.status_code == 302
    anna.refresh_from_db()
    assert anna.relationship_active_at is not None
