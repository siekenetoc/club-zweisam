from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import User
from apps.calendar.models import DateNight
from apps.clubroom.models import Membership
from apps.clubroom.permissions import ADVISOR, GUEST, MODULES
from apps.clubroom.services import create_clubroom
from apps.core.navigation import (
    RUBRICS,
    all_destinations,
    destination_by_key,
    resolve_rubrics,
)
from apps.pages.models import LandingSettings, RubricCopy

pytestmark = pytest.mark.django_db


def make_room():
    owner = User.objects.create_user(
        username="nav-owner", email="nav-owner@example.com", password="sehr-geheim-1234"
    )
    clubroom = create_clubroom(user=owner, name="Navigationsraum", safe_word="Anker")
    return clubroom, owner


def test_registry_has_four_rubrics_with_four_destinations_each():
    assert len(RUBRICS) == 4
    assert [rubric.slug for rubric in RUBRICS] == ["alltag", "naehe", "gespraech", "erinnern"]
    assert all(len(rubric.destinations) == 4 for rubric in RUBRICS)
    keys = [destination.key for _, destination in all_destinations()]
    assert len(keys) == 16
    assert len(set(keys)) == 16
    represented_modules = set()
    for _, destination in all_destinations():
        represented_modules.add(destination.module)
        represented_modules.update(link.module or destination.module for link in destination.links)
        assert destination.path
        assert destination.description
    assert represented_modules == set(MODULES)


def test_deep_talk_is_conversation_and_date_night_is_closeness():
    _, deep_talk = destination_by_key(RUBRICS, "deep_talk")
    _, datenight = destination_by_key(RUBRICS, "datenight")
    assert deep_talk.description.startswith("Ein Gespräch mit Agenda")
    assert destination_by_key(RUBRICS, "deep_talk")[0].slug == "gespraech"
    assert destination_by_key(RUBRICS, "datenight")[0].slug == "naehe"
    assert datenight.label == "DateNight"


def test_calendar_links_to_system_surprises_not_old_advent_calendar():
    _, calendar = destination_by_key(RUBRICS, "calendar")
    link = next(item for item in calendar.links if item.label == "Überraschungen")
    assert link.url_name == "calendar:surprises"
    assert link.path == reverse("calendar:surprises")
    assert "adventskalender" in link.keywords
    assert not any(destination.key == "advent" for _, destination in all_destinations())


def test_owner_sees_complete_4x4_and_sublinks():
    clubroom, owner = make_room()
    membership = Membership.objects.get(clubroom=clubroom, user=owner)
    rubrics = resolve_rubrics(membership)
    assert len(rubrics) == 4
    assert all(len(rubric.destinations) == 4 for rubric in rubrics)
    _, calendar = destination_by_key(rubrics, "calendar")
    _, roulette = destination_by_key(rubrics, "roulette")
    _, playbook = destination_by_key(rubrics, "playbook")
    _, moments = destination_by_key(rubrics, "moments")
    assert {link.label for link in calendar.links} == {"Überraschungen"}
    assert {link.label for link in roulette.links} == {"Gemeinsamkeiten"}
    assert {link.label for link in playbook.links} == {"Flüsterpost"}
    assert {link.label for link in moments.links} == {"Gleichklang", "Museum / Rückblick"}


def test_public_rubrics_and_permission_filtering():
    clubroom, owner = make_room()
    guest_user = User.objects.create_user(
        username="nav-guest", email="nav-guest@example.com", password="sehr-geheim-1234"
    )
    Membership.objects.create(clubroom=clubroom, user=guest_user, role=GUEST)
    advisor_user = User.objects.create_user(
        username="nav-advisor", email="nav-advisor@example.com", password="sehr-geheim-1234"
    )
    Membership.objects.create(clubroom=clubroom, user=advisor_user, role=ADVISOR)

    public = resolve_rubrics(include_all=True)
    assert len(public) == 4
    assert all(len(rubric.destinations) == 4 for rubric in public)

    guest_membership = Membership.objects.get(clubroom=clubroom, user=guest_user)
    guest_rubrics = resolve_rubrics(guest_membership)
    assert [rubric.slug for rubric in guest_rubrics] == ["alltag"]
    assert [destination.key for destination in guest_rubrics[0].destinations] == ["lounge"]

    advisor_membership = Membership.objects.get(clubroom=clubroom, user=advisor_user)
    advisor_rubrics = resolve_rubrics(advisor_membership)
    visible_keys = {
        destination.key for rubric in advisor_rubrics for destination in rubric.destinations
    }
    assert visible_keys == {"lounge", "deep_talk"}
    assert all(len(rubric.destinations) >= 1 for rubric in advisor_rubrics)


def test_rubric_copy_overrides_label_and_falls_back_when_blank():
    copy = RubricCopy.objects.get(slug="gespraech")
    copy.title = "Miteinander reden"
    copy.claim = "Was wollen wir klären?"
    copy.description = ""
    copy.save()
    rubrics = {rubric.slug: rubric for rubric in resolve_rubrics(include_all=True)}
    assert rubrics["gespraech"].label == "Miteinander reden"
    assert rubrics["gespraech"].claim == "Was wollen wir klären?"
    assert rubrics["gespraech"].description.startswith("Werkzeuge und Anlässe")


def test_landing_contains_story_rubrics_and_keeps_hero_mockup(client):
    response = client.get(reverse("clubroom:home"))
    content = response.content.decode()
    assert response.status_code == 200
    assert "Eine kleine Geschichte," in content
    assert "Eure Geschichte" in content
    assert "werden kann." in content
    assert "Club Zweisam - Ein Raum nur für euch zwei." in content
    assert "Vier Bereiche. Je vier Funktionen." in content
    for rubric in RUBRICS:
        assert f'id="rubrik-{rubric.slug}"' in content
        for destination in rubric.destinations:
            assert destination.label in content
    assert "Überraschungen" in content
    assert "hero-chat.webp" in content or "hero_slides" in content
    assert content.index("Eine kleine Geschichte,") < content.index(
        "Vier Bereiche. Je vier Funktionen."
    )


def test_landing_rubric_section_copy_is_editable(client):
    settings = LandingSettings.load()
    settings.rubrics_kicker = "Eure vier Bereiche"
    settings.rubrics_title = "Vier Bereiche, ein Raum."
    settings.rubrics_intro = "Eigener Einleitungstext."
    settings.save()
    content = client.get(reverse("clubroom:home")).content.decode()
    assert "Eure vier Bereiche" in content
    assert "Vier Bereiche, ein Raum." in content
    assert "Eigener Einleitungstext." in content


def test_desktop_mega_menu_renders_four_triggers_and_panels(client):
    clubroom, owner = make_room()
    client.force_login(owner)
    content = client.get(reverse("lounge:index")).content.decode()
    assert 'aria-label="Hauptnavigation"' in content
    for rubric in RUBRICS:
        assert f'aria-controls="mega-panel-{rubric.slug}"' in content
        assert f'id="mega-panel-{rubric.slug}"' in content
    assert "Mehr" not in content.split('aria-label="Hauptnavigation"')[1].split("</header>")[0]
    assert "mega-panel-gespraech" in content
    assert "Deep Talk" in content
    assert "DateNight" in content
    assert "Rubriken" in content
    assert "Krisenmodus und Hilfe" in content
    assert "nav-unread-desktop" in content


def test_restricted_role_gets_no_empty_rubrics_or_owner_tools(client):
    clubroom, owner = make_room()
    guest = User.objects.create_user(
        username="nav-guest-view", email="nav-guest-view@example.com", password="sehr-geheim-1234"
    )
    Membership.objects.create(clubroom=clubroom, user=guest, role=GUEST)
    client.force_login(guest)
    content = client.get(reverse("lounge:index")).content.decode()
    assert 'aria-controls="mega-panel-alltag"' in content
    assert 'aria-controls="mega-panel-gespraech"' not in content
    assert "Deep Talk" not in content
    assert "DateNight" not in content


def test_navigation_api_returns_visible_rubrics_and_links(client):
    clubroom, owner = make_room()
    client.force_login(owner)
    response = client.get("/api/v1/navigation/")
    assert response.status_code == 200
    data = response.json()
    assert len(data["rubrics"]) == 4
    assert all(len(rubric["destinations"]) == 4 for rubric in data["rubrics"])
    groups = {rubric["slug"]: rubric for rubric in data["rubrics"]}
    assert [d["label"] for d in groups["gespraech"]["destinations"]][0] == "Deep Talk"
    assert [d["label"] for d in groups["naehe"]["destinations"]][0] == "DateNight"
    calendar = next(d for d in groups["alltag"]["destinations"] if d["key"] == "calendar")
    assert calendar["links"][0]["label"] == "Überraschungen"
    assert calendar["links"][0]["url"] == reverse("calendar:surprises")


def test_admin_content_lists_rubrics_and_edits_copy(client):
    root = User.objects.create_superuser(
        username="nav-root", email="nav-root@example.com", password="sehr-geheim-1234"
    )
    client.force_login(root)
    overview = client.get(reverse("admin_panel:content"))
    assert overview.status_code == 200
    content = overview.content.decode()
    assert "Rubrik-Texte" in content
    assert "Erinnern &amp; Anerkennen" in content
    rubric = RubricCopy.objects.get(slug="naehe")
    edit_url = reverse("admin_panel:content_edit", args=["rubric", rubric.pk])
    page = client.get(edit_url)
    assert page.status_code == 200
    assert "Nähe" in page.content.decode()
    response = client.post(
        edit_url,
        {
            "title": "Nähe & Zeit",
            "claim": "Was bringt uns einander näher?",
            "description": "Gemeinsame Zeit und Gesten.",
        },
    )
    assert response.status_code == 302
    rubric.refresh_from_db()
    assert rubric.title == "Nähe & Zeit"


def test_dock_badge_shows_pending_datenight_from_partner(client):
    clubroom, owner = make_room()
    partner = User.objects.create_user(
        username="nav-partner", email="nav-partner@example.com", password="sehr-geheim-1234"
    )
    DateNight.objects.create(
        clubroom=clubroom,
        proposed_by=partner,
        scheduled_for=timezone.now() + timedelta(days=2),
        motto="Abend zu zweit",
    )
    client.force_login(owner)
    response = client.get(reverse("lounge:index"))
    content = response.content.decode()
    assert 'id="nav-datenight-dock-badge"' in content
    assert ">1</span>" in content
    assert response.context["nav_datenight_pending"] == 1


def test_navigation_api_filters_guest(client):
    clubroom, owner = make_room()
    guest = User.objects.create_user(
        username="nav-guest-api", email="nav-guest-api@example.com", password="sehr-geheim-1234"
    )
    Membership.objects.create(clubroom=clubroom, user=guest, role=GUEST)
    client.force_login(guest)
    response = client.get("/api/v1/navigation/")
    assert response.status_code == 200
    data = response.json()
    assert len(data["rubrics"]) == 1
    assert [d["key"] for d in data["rubrics"][0]["destinations"]] == ["lounge"]
