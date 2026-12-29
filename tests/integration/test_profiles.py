from datetime import timedelta

import pytest
from django.db import connection
from django.urls import reverse
from django.utils import timezone

from apps.accounts.gdpr import delete_user_data, export_user_data
from apps.accounts.models import User
from apps.clubroom.models import Membership
from apps.clubroom.permissions import GUEST, OWNER
from apps.clubroom.services import create_clubroom
from apps.feed.models import (
    EVENT_CHECKIN_CREATED,
    EVENT_PROFILE_COMPLETED,
    FeedEvent,
    Notification,
)
from apps.lounge.models import CHECKIN_SOURCE_ONBOARDING, CheckIn
from apps.lounge.services import barometer, next_action
from apps.preferences.models import PreferenceAnswer, PreferenceQuestion
from apps.profiles.models import (
    MODE_TOGETHER,
    POLARITY_DISLIKE,
    POLARITY_LIKE,
    MemberProfile,
    OnboardingProgress,
    ProfileTrait,
    TraitCatalogItem,
)
from apps.profiles.services import complete_onboarding, save_onboarding_check_in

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


def catalog_ids(polarity, count):
    return list(
        TraitCatalogItem.objects.filter(polarity=polarity, is_active=True)
        .order_by("order", "id")
        .values_list("pk", flat=True)[:count]
    )


def run_onboarding(client, user, *, mode="solo", display_name=None, like_count=3, dislike_count=2):
    client.force_login(user)
    display_name = display_name or f"{user.username.title()} Test"
    response = client.post(reverse("profiles:onboarding"), {"step": "mode", "mode": mode})
    assert response.status_code == 302
    response = client.post(
        reverse("profiles:onboarding"),
        {
            "step": "identity",
            "display_name": display_name,
            "pronouns": "sie/ihr",
            "bio": "Ein paar Zeilen über mich.",
        },
    )
    assert response.status_code == 302
    response = client.post(
        reverse("profiles:onboarding"),
        {
            "step": "likes",
            "catalog_items": catalog_ids(POLARITY_LIKE, like_count),
            "custom": "eigene kleine Freude",
        },
    )
    assert response.status_code == 302
    response = client.post(
        reverse("profiles:onboarding"),
        {
            "step": "dislikes",
            "catalog_items": catalog_ids(POLARITY_DISLIKE, dislike_count),
            "custom": "",
        },
    )
    assert response.status_code == 302
    response = client.post(
        reverse("profiles:onboarding"),
        {
            "step": "needs",
            "communication_need": "Erst kurz durchatmen, dann in Ruhe sprechen.",
            "conflict_need": "Keine Vorwürfe.",
            "closeness_need": "Zeit ohne Handy.",
        },
    )
    assert response.status_code == 302
    response = client.post(
        reverse("profiles:onboarding"),
        {
            "step": "focus",
            "current_focus": "Mehr gemeinsame Abende.",
            "daily_rhythm": "Freie Abende meist Dienstag und Donnerstag.",
        },
    )
    assert response.status_code == 302
    response = client.post(
        reverse("profiles:onboarding"),
        {
            "step": "quotes",
            "like_answer": "ein langer Spaziergang am Wasser",
            "dislike_answer": "laute Überraschungen",
        },
    )
    assert response.status_code == 302
    response = client.post(
        reverse("profiles:onboarding"),
        {"step": "checkin", "mood": 4, "energy": 3, "closeness": 5},
    )
    return response


def test_solo_onboarding_populates_profile_lounge_and_initial_data(client):
    clubroom, anna, bea = make_room()
    response = run_onboarding(client, anna)
    assert response.status_code == 302
    assert "schritt=done" in response.url or "schritt=handoff" in response.url

    membership = Membership.objects.get(clubroom=clubroom, user=anna)
    assert membership.role == OWNER
    progress = OnboardingProgress.objects.get(clubroom=clubroom, user=anna)
    assert progress.completed_at is not None
    assert progress.mode == "solo"

    profile = MemberProfile.objects.get(clubroom=clubroom, user=anna)
    assert profile.profile_released_at is not None
    assert profile.communication_need == "Erst kurz durchatmen, dann in Ruhe sprechen."
    assert profile.current_focus == "Mehr gemeinsame Abende."

    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT communication_need FROM profiles_memberprofile WHERE id = %s", [profile.pk]
        )
        stored = cursor.fetchone()[0]
    assert "durchatmen" not in stored
    assert stored.startswith("enc:v1:")

    assert (
        ProfileTrait.objects.filter(clubroom=clubroom, user=anna, polarity=POLARITY_LIKE).count()
        == 4
    )
    assert (
        ProfileTrait.objects.filter(clubroom=clubroom, user=anna, polarity=POLARITY_DISLIKE).count()
        == 2
    )
    custom = ProfileTrait.objects.get(
        clubroom=clubroom, user=anna, polarity=POLARITY_LIKE, catalog_item__isnull=True
    )
    assert custom.custom_label == "eigene kleine Freude"
    with connection.cursor() as cursor:
        cursor.execute("SELECT custom_label FROM profiles_profiletrait WHERE id = %s", [custom.pk])
        stored_custom = cursor.fetchone()[0]
    assert "kleine Freude" not in stored_custom
    assert stored_custom.startswith("enc:v1:")

    check_in = CheckIn.objects.get(clubroom=clubroom, user=anna)
    assert check_in.source == CHECKIN_SOURCE_ONBOARDING
    assert (check_in.mood, check_in.energy, check_in.closeness) == (4, 3, 5)
    assert not FeedEvent.objects.filter(
        clubroom=clubroom, event_type=EVENT_CHECKIN_CREATED
    ).exists()
    assert barometer(clubroom)["total"] == 1
    assert FeedEvent.objects.filter(clubroom=clubroom, event_type=EVENT_PROFILE_COMPLETED).exists()
    assert Notification.objects.filter(user=bea, event_type=EVENT_PROFILE_COMPLETED).exists()

    assert PreferenceAnswer.objects.filter(clubroom=clubroom, user=anna).count() == 2
    client.force_login(bea)
    response = client.get(reverse("lounge:index"))
    spotlight = response.context["preference_spotlight"]
    assert spotlight is not None
    assert spotlight["user"] == anna
    assert spotlight["answer"] in {"ein langer Spaziergang am Wasser", "laute Überraschungen"}
    assert spotlight["answer"] in response.content.decode()

    client.force_login(anna)
    response = client.get(reverse("profiles:onboarding"))
    assert response.status_code == 200
    assert "Euer Startpunkt steht" in response.content.decode()
    assert "eigene kleine Freude" in client.get(reverse("profiles:me")).content.decode()


def test_onboarding_minimum_likes_validation(client):
    clubroom, anna, _bea = make_room()
    client.force_login(anna)
    client.post(reverse("profiles:onboarding"), {"step": "mode", "mode": "solo"})
    response = client.post(
        reverse("profiles:onboarding"),
        {"step": "identity", "display_name": "Anna", "bio": ""},
    )
    assert response.status_code == 200
    assert "Über mich" in response.content.decode()
    client.post(
        reverse("profiles:onboarding"),
        {"step": "identity", "display_name": "Anna", "bio": "Ein paar Sätze."},
    )
    response = client.post(
        reverse("profiles:onboarding"),
        {"step": "likes", "catalog_items": catalog_ids(POLARITY_LIKE, 1), "custom": ""},
    )
    assert response.status_code == 200
    assert "mindestens 3" in response.content.decode()
    assert not ProfileTrait.objects.filter(clubroom=clubroom, user=anna).exists()


def test_together_mode_handoff_and_reveal(client):
    clubroom, anna, bea = make_room()
    response = run_onboarding(client, anna, mode=MODE_TOGETHER)
    assert response.status_code == 302
    assert "schritt=handoff" in response.url
    anna_progress = OnboardingProgress.objects.get(clubroom=clubroom, user=anna)
    bea_progress = OnboardingProgress.objects.get(clubroom=clubroom, user=bea)
    assert anna_progress.mode == MODE_TOGETHER
    assert bea_progress.mode == MODE_TOGETHER
    assert "mode" in bea_progress.completed_steps
    assert bea_progress.completed_at is None

    client.force_login(bea)
    response = client.get(reverse("profiles:partner"))
    assert response.status_code == 200
    assert "richtet den Startpunkt noch ein" in response.content.decode()
    assert "ein langer Spaziergang am Wasser" not in response.content.decode()
    handoff_for_bea = client.get(reverse("profiles:onboarding") + "?schritt=handoff")
    assert handoff_for_bea.status_code == 302
    assert "schritt=identity" in handoff_for_bea.url

    client.force_login(anna)
    handoff = client.get(reverse("profiles:onboarding") + "?schritt=handoff")
    assert handoff.status_code == 200
    assert "Gerät weitergeben" in handoff.content.decode()

    response = run_onboarding(client, bea, mode=MODE_TOGETHER)
    assert response.status_code == 302
    assert "schritt=done" in response.url
    bea_progress.refresh_from_db()
    assert bea_progress.completed_at is not None
    done = client.get(reverse("profiles:onboarding") + "?schritt=done")
    assert done.status_code == 200
    assert "Gemeinsam mögt ihr" in done.content.decode()

    client.force_login(anna)
    partner = client.get(reverse("profiles:partner"))
    assert partner.status_code == 200
    assert "ein langer Spaziergang am Wasser" in partner.content.decode()


def test_partner_profile_highlights_latest_checkin_time_and_values(client):
    clubroom, anna, bea = make_room()
    run_onboarding(client, anna)
    client.force_login(bea)
    response = client.get(reverse("profiles:partner"))
    assert response.status_code == 200
    assert response.context["latest_check_in"] is not None
    assert response.context["latest_check_in_when"].startswith("Heute,")
    content = response.content.decode()
    assert "Letzter Check-in von Anna Test" in content
    assert response.context["latest_check_in_when"] in content
    assert "Stimmung" in content
    assert ">4<span" in content
    assert ">3<span" in content
    assert ">5<span" in content


def test_partner_profile_released_in_solo_and_hidden_before(client):
    clubroom, anna, bea = make_room()
    client.force_login(anna)
    client.get(reverse("profiles:onboarding"))
    client.post(
        reverse("profiles:onboarding"),
        {
            "step": "identity",
            "display_name": "Anna",
            "pronouns": "",
            "bio": "Geheimer Bio-Text",
        },
    )
    assert client.get(reverse("profiles:partner")).status_code == 200
    assert (
        "richtet den Startpunkt noch ein"
        in client.get(reverse("profiles:partner")).content.decode()
    )

    run_onboarding(client, anna, mode="solo")
    client.force_login(bea)
    response = client.get(reverse("profiles:partner"))
    body = response.content.decode()
    assert response.status_code == 200
    assert "Ein paar Zeilen über mich." in body
    assert "ein langer Spaziergang am Wasser" in body


def test_profile_edit_saves_identity_traits_and_needs(client):
    clubroom, anna, _bea = make_room()
    run_onboarding(client, anna)
    client.force_login(anna)
    response = client.post(
        reverse("profiles:me"),
        {
            "section": "identity",
            "display_name": "Anna Neu",
            "pronouns": "sie/ihr",
            "bio": "Neue Bio",
        },
    )
    assert response.status_code == 302
    anna.refresh_from_db()
    assert anna.display_name == "Anna Neu"
    assert anna.bio == "Neue Bio"

    new_likes = catalog_ids(POLARITY_LIKE, 4)
    response = client.post(
        reverse("profiles:me"),
        {
            "section": "likes",
            "catalog_items": new_likes,
            "custom": "eigener Wunsch\nnoch eine Zeile",
        },
    )
    assert response.status_code == 302
    assert (
        ProfileTrait.objects.filter(clubroom=clubroom, user=anna, polarity=POLARITY_LIKE).count()
        == 6
    )

    response = client.post(
        reverse("profiles:me"),
        {
            "section": "needs",
            "communication_need": "Kurz Luft holen.",
            "conflict_need": "",
            "closeness_need": "Gemeinsam kochen.",
            "current_focus": "Mehr Nähe im Alltag.",
            "daily_rhythm": "",
        },
    )
    assert response.status_code == 302
    profile = MemberProfile.objects.get(clubroom=clubroom, user=anna)
    assert profile.communication_need == "Kurz Luft holen."
    assert profile.closeness_need == "Gemeinsam kochen."

    response = client.get(reverse("profiles:me"))
    assert response.status_code == 200
    body = response.content.decode()
    assert "Ich mag" in body
    assert "eigener Wunsch" in body


def test_profile_access_is_owner_only(client):
    clubroom, anna, _bea = make_room()
    guest = User.objects.create_user(
        username="gast", email="gast@example.com", password="sehr-geheim-1234"
    )
    outsider = User.objects.create_user(
        username="fremd", email="fremd@example.com", password="sehr-geheim-1234"
    )
    Membership.objects.create(clubroom=clubroom, user=guest, role=GUEST)
    for user in (guest, outsider):
        client.force_login(user)
        assert client.get(reverse("profiles:me")).status_code == 403
        assert client.get(reverse("profiles:partner")).status_code == 403
        assert client.get(reverse("profiles:onboarding")).status_code == 403


def test_incomplete_owner_sees_onboarding_conductor_and_lounge_banner(client):
    clubroom, anna, _bea = make_room()
    action = next_action(clubroom=clubroom, user=anna)
    assert action is not None
    assert action["key"] == "onboarding"
    assert action["url"] == reverse("profiles:onboarding")

    client.force_login(anna)
    response = client.get(reverse("lounge:index"))
    assert response.status_code == 200
    assert response.context["onboarding_needed"] is True
    assert response.context["onboarding_any_open"] is True
    assert response.context["onboarding_own_done"] == 0
    assert response.context["onboarding_own_total"] == 7
    assert response.context["onboarding_own_next_url"] == (
        reverse("profiles:onboarding") + "?schritt=identity"
    )
    assert (
        response.context["onboarding_partner_user"]
        == clubroom.memberships.get(user__username="bea").user
    )
    body = response.content.decode()
    assert "Startpunkt" in body
    assert "Dein Fahrplan" in body
    assert "Fahrplan von bea" in body
    assert "Direkt zu deinen offenen Punkten" in body
    response = client.get(reverse("clubroom:home"))
    assert "Startpunkt" in response.content.decode()
    response = client.get(reverse("profiles:onboarding"))
    assert response.status_code == 200
    assert "Wie möchtet ihr starten?" in response.content.decode()
    assert client.get(reverse("profiles:me")).status_code == 200


def test_lounge_shows_partner_checklist_while_own_fahrplan_is_done(client):
    clubroom, anna, _bea = make_room()
    run_onboarding(client, anna)
    client.force_login(anna)
    response = client.get(reverse("lounge:index"))
    assert response.status_code == 200
    context = response.context
    assert context["onboarding_needed"] is False
    assert context["onboarding_any_open"] is True
    assert context["onboarding_own_done"] == 6
    assert context["onboarding_own_total"] == 6
    assert context["onboarding_own_next_url"] == ""
    assert context["onboarding_partner_done"] == 0
    assert context["onboarding_partner_total"] == 7
    body = response.content.decode()
    assert "Dein Fahrplan ist fertig" in body
    assert "Fahrplan von bea" in body
    assert "Euer Fahrplan ist noch nicht vollständig" in body


def test_profile_gdpr_export_and_delete(client):
    clubroom, anna, _bea = make_room()
    run_onboarding(client, anna)
    anna.refresh_from_db()
    payload = export_user_data(anna)
    serialized = str(payload)
    assert "Erst kurz durchatmen" in serialized
    assert "eigene kleine Freude" in serialized
    assert "onboarding_progress" in serialized
    assert len(payload["profile_traits"]) == 6

    delete_user_data(anna)
    assert not MemberProfile.objects.filter(user=anna).exists()
    assert not ProfileTrait.objects.filter(user=anna).exists()
    assert not OnboardingProgress.objects.filter(user=anna).exists()
    anna.refresh_from_db()
    assert anna.display_name == ""
    assert anna.bio == ""


def test_checkin_first_wins_for_onboarding_baseline(client):
    clubroom, anna, _bea = make_room()
    existing = CheckIn.objects.create(clubroom=clubroom, user=anna, mood=2, energy=2, closeness=2)
    saved = save_onboarding_check_in(clubroom=clubroom, user=anna, mood=5, energy=5, closeness=5)
    assert saved.pk == existing.pk
    existing.refresh_from_db()
    assert (existing.mood, existing.energy, existing.closeness) == (2, 2, 2)


def test_complete_onboarding_rejects_missing_baseline(client):
    clubroom, anna, _bea = make_room()
    from django.core.exceptions import ValidationError

    with pytest.raises(ValidationError):
        complete_onboarding(clubroom=clubroom, user=anna)


def test_manual_entries_update_checklist_and_complete_onboarding(client):
    clubroom, anna, bea = make_room()
    client.force_login(anna)
    client.post(
        reverse("profiles:me"),
        {
            "section": "identity",
            "display_name": "Anna Manuell",
            "pronouns": "",
            "bio": "Kurz über mich.",
        },
    )
    client.post(
        reverse("profiles:me"),
        {
            "section": "likes",
            "catalog_items": catalog_ids(POLARITY_LIKE, 3),
            "custom": "",
        },
    )
    client.post(
        reverse("profiles:me"),
        {
            "section": "dislikes",
            "catalog_items": catalog_ids(POLARITY_DISLIKE, 2),
            "custom": "",
        },
    )
    response = client.get(reverse("profiles:onboarding") + "?schritt=mode")
    assert response.status_code == 200
    rows = {row["key"]: row for row in response.context["step_rows"]}
    assert rows["identity"]["done"] is True
    assert rows["likes"]["done"] is True
    assert rows["dislikes"]["done"] is True
    assert rows["needs"]["done"] is False
    assert rows["focus"]["done"] is False
    assert rows["quotes"]["done"] is False
    assert rows["checkin"]["done"] is False
    progress = OnboardingProgress.objects.get(clubroom=clubroom, user=anna)
    assert progress.completed_at is None

    client.post(
        reverse("profiles:me"),
        {
            "section": "needs",
            "communication_need": "Bitte kurz zuhören.",
            "conflict_need": "",
            "closeness_need": "",
            "current_focus": "Mehr Zeit zu zweit.",
            "daily_rhythm": "",
        },
    )
    for key, answer in (
        ("like-alltag", "ein ruhiger Morgen"),
        ("dislike-no-go", "Druck im Alltag"),
    ):
        question = PreferenceQuestion.objects.get(key=key)
        response = client.post(
            reverse("preferences:answer"),
            {"question_id": question.pk, "answer": answer},
        )
        assert response.status_code == 302

    response = client.post(
        reverse("lounge:check_in"),
        {"mood": 4, "energy": 4, "closeness": 4},
    )
    assert response.status_code == 302
    progress.refresh_from_db()
    assert progress.completed_at is not None
    profile = MemberProfile.objects.get(clubroom=clubroom, user=anna)
    assert profile.profile_released_at is not None

    response = client.get(reverse("profiles:onboarding"))
    assert response.status_code == 200
    assert "Euer Startpunkt steht" in response.content.decode()
    rows = {row["key"]: row for row in response.context["step_rows"]}
    assert all(row["done"] for row in rows.values())

    client.force_login(bea)
    partner_body = client.get(reverse("profiles:partner")).content.decode()
    assert "Anna Manuell" in partner_body
    assert "ein ruhiger Morgen" in partner_body


def test_empty_about_me_keeps_identity_check_open_and_can_be_filled(client):
    clubroom, anna, _bea = make_room()
    run_onboarding(client, anna)
    anna.refresh_from_db()
    anna.bio = ""
    anna.save(update_fields=["bio"])
    client.force_login(anna)
    response = client.get(reverse("lounge:index"))
    context = response.context
    assert context["onboarding_own_done"] == 5
    assert context["onboarding_own_total"] == 6
    assert context["onboarding_own_next_url"] == (
        reverse("profiles:onboarding") + "?schritt=identity"
    )
    assert "Offen" in response.content.decode()

    edit = client.get(reverse("profiles:onboarding") + "?schritt=identity")
    assert edit.status_code == 200
    response = client.post(
        reverse("profiles:onboarding"),
        {
            "step": "identity",
            "display_name": anna.display_name,
            "pronouns": anna.pronouns,
            "bio": "Jetzt steht hier etwas über mich.",
        },
    )
    assert response.status_code == 302, response.content.decode()
    response = client.get(reverse("lounge:index"))
    assert response.context["onboarding_own_done"] == 6
    assert response.context["onboarding_own_next_url"] == ""


def test_start_checkin_disappears_from_fahrplan_after_onboarding(client):
    clubroom, anna, _bea = make_room()
    run_onboarding(client, anna)
    check_in = CheckIn.objects.get(clubroom=clubroom, user=anna)
    check_in.date = timezone.localdate() - timedelta(days=1)
    check_in.save(update_fields=["date"])

    client.force_login(anna)
    response = client.get(reverse("lounge:index"))
    assert response.status_code == 200
    assert response.context["onboarding_needed"] is False
    assert response.context["onboarding_own_done"] == 6
    assert response.context["onboarding_own_total"] == 6
    assert response.context["onboarding_own_next_url"] == ""
    assert all(item["key"] != "checkin" for item in response.context["onboarding_own_checks"])

    done = client.get(reverse("profiles:onboarding") + "?schritt=done")
    assert done.status_code == 200
    rows = {row["key"]: row for row in done.context["step_rows"]}
    assert "checkin" not in rows

    profile = client.get(reverse("profiles:me"))
    assert profile.status_code == 200
    checks = profile.context["completion"]["checks"]
    assert all(item["key"] != "checkin" for item in checks)
    assert profile.context["completion"]["done_count"] == 6


def test_first_existing_checkin_satisfies_onboarding_regardless_of_date(client):
    from apps.profiles.services import onboarding_missing

    clubroom, anna, _bea = make_room()
    run_onboarding(client, anna)
    anna.refresh_from_db()
    progress = OnboardingProgress.objects.get(clubroom=clubroom, user=anna)
    check_in = CheckIn.objects.get(clubroom=clubroom, user=anna)
    check_in.date = timezone.localdate() - timedelta(days=3)
    check_in.save(update_fields=["date"])
    progress.completed_at = None
    progress.save(update_fields=["completed_at"])

    assert onboarding_missing(clubroom, anna, progress) == []
    completed = complete_onboarding(clubroom=clubroom, user=anna)
    assert completed.completed_at is not None


def test_live_fahrplan_endpoints_refresh_after_section_is_saved(client):
    clubroom, anna, _bea = make_room()
    client.force_login(anna)

    lounge = client.get(reverse("lounge:index"))
    lounge_version = lounge.context["onboarding_live_version"]
    assert reverse("lounge:onboarding_live") in lounge.content.decode()
    assert client.get(reverse("lounge:onboarding_live"), {"v": lounge_version}).status_code == 204
    client.post(
        reverse("profiles:me"),
        {
            "section": "identity",
            "display_name": "Anna Live",
            "pronouns": "",
            "bio": "Neu eingetragen.",
        },
    )
    updated = client.get(reverse("lounge:onboarding_live"), {"v": lounge_version})
    assert updated.status_code == 200
    assert updated.context["onboarding_own_done"] == 1
    assert "Neu eingetragen" not in updated.content.decode()
    new_lounge_version = updated.context["live_version"]
    assert (
        client.get(reverse("lounge:onboarding_live"), {"v": new_lounge_version}).status_code == 204
    )

    profile_page = client.get(reverse("profiles:me"))
    profile_version = profile_page.context["profile_live_version"]
    assert reverse("profiles:profile_status_live") in profile_page.content.decode()
    assert (
        client.get(reverse("profiles:profile_status_live"), {"v": profile_version}).status_code
        == 204
    )
    client.post(
        reverse("profiles:me"),
        {
            "section": "likes",
            "catalog_items": catalog_ids(POLARITY_LIKE, 3),
            "custom": "",
        },
    )
    updated_profile = client.get(reverse("profiles:profile_status_live"), {"v": profile_version})
    assert updated_profile.status_code == 200
    assert updated_profile.context["completion"]["done_count"] == 2
    assert "Ich mag" in updated_profile.content.decode()

    onboarding = client.get(reverse("profiles:onboarding") + "?schritt=mode")
    fahrplan_version = onboarding.context["onboarding_fahrplan_version"]
    assert reverse("profiles:onboarding_fahrplan_live") in onboarding.content.decode()
    assert (
        client.get(
            reverse("profiles:onboarding_fahrplan_live"),
            {"schritt": "mode", "v": fahrplan_version},
        ).status_code
        == 204
    )
    client.post(
        reverse("profiles:onboarding"),
        {
            "step": "dislikes",
            "catalog_items": catalog_ids(POLARITY_DISLIKE, 2),
            "custom": "",
        },
    )
    updated_fahrplan = client.get(
        reverse("profiles:onboarding_fahrplan_live"),
        {"schritt": "mode", "v": fahrplan_version},
    )
    assert updated_fahrplan.status_code == 200
    assert "Ich mag nicht" in updated_fahrplan.content.decode()
    rows = {row["key"]: row for row in updated_fahrplan.context["step_rows"]}
    assert rows["dislikes"]["done"] is True


def test_shared_likes_requires_both_released(client):
    from apps.profiles.services import shared_likes

    clubroom, anna, bea = make_room()
    run_onboarding(client, anna)
    assert shared_likes(clubroom) == []
    run_onboarding(client, bea)
    shared = shared_likes(clubroom)
    assert shared
    assert len(shared) >= 2
