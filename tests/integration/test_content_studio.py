import json

import pytest
from django.core.management import call_command
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import User
from apps.clubroom.models import Membership
from apps.clubroom.permissions import OWNER
from apps.clubroom.services import create_clubroom
from apps.content_studio.models import ContentDraft, ContentUsage
from apps.content_studio.services.generation import generate_candidates
from apps.content_studio.services.publishing import approve_draft
from apps.content_studio.services.rotation import pick_for_clubroom
from apps.moments.models import question_for
from apps.playbook.models import Challenge
from apps.roulette.models import Deck, Question
from apps.roulette.services import start_round

pytestmark = pytest.mark.django_db


class FakeProvider:
    name = "fake"
    model_name = "fake-model"

    def __init__(self, items):
        self.items = items

    def generate_json(self, *, system_prompt, user_prompt):
        return {"items": self.items}


def make_room():
    anna = User.objects.create_user(
        username="anna", email="anna@example.com", password="sehr-geheim-1234"
    )
    bea = User.objects.create_user(
        username="bea", email="bea@example.com", password="sehr-geheim-1234"
    )
    clubroom = create_clubroom(user=anna, name="Content-Raum", safe_word="Anker")
    Membership.objects.create(clubroom=clubroom, user=bea, role=OWNER)
    return clubroom, anna, bea


def make_platform_admin():
    return User.objects.create_superuser(
        username="root", email="root@example.com", password="sehr-geheim-1234"
    )


def fake_provider(monkeypatch, items):
    monkeypatch.setattr(
        "apps.content_studio.services.generation.get_provider",
        lambda: FakeProvider(items),
    )


def test_generate_creates_pending_drafts_and_skips_duplicates(monkeypatch):
    admin = make_platform_admin()
    fake_provider(
        monkeypatch,
        [
            {"deck_code": "A", "text": "Wann hast du dich das letzte Mal leicht gefühlt?"},
            {"deck_code": "A", "text": "Wann hast du dich das letzte Mal leicht gefühlt?"},
        ],
    )
    batch = generate_candidates(
        content_type="roulette.question",
        count=2,
        params={"deck_code": "A"},
        actor=admin,
    )
    assert batch.created_count == 1
    assert batch.rejected_count == 1
    assert ContentDraft.objects.filter(status="pending").count() == 1


def test_approve_publishes_target_object_and_prevents_duplicate(monkeypatch):
    admin = make_platform_admin()
    fake_provider(
        monkeypatch,
        [{"deck_code": "A", "text": "Was hilft dir, heute Abend zur Ruhe zu kommen?"}],
    )
    generate_candidates(
        content_type="roulette.question",
        count=1,
        params={"deck_code": "A"},
        actor=admin,
    )
    draft = ContentDraft.objects.get()
    approve_draft(draft=draft, actor=admin)

    draft.refresh_from_db()
    assert draft.status == "published"
    assert Question.objects.filter(text="Was hilft dir, heute Abend zur Ruhe zu kommen?").exists()

    fake_provider(
        monkeypatch,
        [{"deck_code": "A", "text": "Was hilft dir, heute Abend zur Ruhe zu kommen?"}],
    )
    second = generate_candidates(
        content_type="roulette.question",
        count=1,
        params={"deck_code": "A"},
        actor=admin,
    )
    assert second.created_count == 0


def test_stage_three_requires_explicit_approval(monkeypatch):
    admin = make_platform_admin()
    item = {
        "category": "naehe",
        "title": "Bewusste Nähe",
        "description": "Eine ruhige Übung mit klarer Absprache und jederzeitiger Pause.",
        "duration_min": 10,
        "intensity": 2,
        "consent_stage": 3,
        "points": 1,
    }
    fake_provider(monkeypatch, [item])
    batch = generate_candidates(
        content_type="playbook.challenge",
        count=1,
        params={},
        actor=admin,
    )
    assert batch.created_count == 0

    assert Challenge.objects.filter(title="Bewusste Nähe").exists() is False
    fake_provider(monkeypatch, [item])
    batch = generate_candidates(
        content_type="playbook.challenge",
        count=1,
        params={"allow_stage3": True},
        actor=admin,
    )
    assert batch.created_count == 1


def test_studio_requires_platform_admin(client):
    staff = User.objects.create_user(
        username="staff",
        email="staff@example.com",
        password="sehr-geheim-1234",
        is_staff=True,
    )
    client.force_login(staff)
    response = client.get(reverse("content_studio:index"))
    assert response.status_code == 403

    admin = make_platform_admin()
    client.force_login(admin)
    response = client.get(reverse("content_studio:index"))
    assert response.status_code == 200


@override_settings(CONTENT_ROTATION_ENABLED=True)
def test_rotation_prefers_unseen_content():
    clubroom, _, _ = make_room()
    deck = Deck.objects.create(code="T", title="Testdeck", intensity=1)
    first = Question.objects.create(deck=deck, order=1, text="Erste Rotationsfrage?")
    second = Question.objects.create(deck=deck, order=2, text="Zweite Rotationsfrage?")

    picked_one = pick_for_clubroom(
        clubroom,
        "roulette.question",
        limit=1,
        filters={"deck_code": "T"},
        seed="rotation-test",
    )[0]
    picked_two = pick_for_clubroom(
        clubroom,
        "roulette.question",
        limit=1,
        filters={"deck_code": "T"},
        seed="rotation-test",
    )[0]

    assert {picked_one.pk, picked_two.pk} == {first.pk, second.pk}
    assert picked_one.pk != picked_two.pk


def test_daily_question_is_stable_per_clubroom_and_day():
    clubroom, _, _ = make_room()
    day = timezone.localdate()
    first = question_for(day, clubroom)
    second = question_for(day, clubroom)
    assert first == second
    assert (
        ContentUsage.objects.filter(
            clubroom=clubroom,
            content_type="moments.daily_question",
            period_key=day.isoformat(),
        ).count()
        == 1
    )


@override_settings(ROULETTE_QUESTIONS_PER_ROUND=2)
def test_roulette_round_uses_rotating_question_subset():
    clubroom, anna, _ = make_room()
    deck = Deck.objects.get(code="A")
    round_obj = start_round(clubroom=clubroom, deck=deck, user=anna)
    assert round_obj.question_links.count() == 2


def test_studio_generate_and_approve_view(client, monkeypatch):
    admin = make_platform_admin()
    client.force_login(admin)
    fake_provider(
        monkeypatch,
        [{"deck_code": "B", "text": "Wann hast du dich zuletzt neugierig gefühlt?"}],
    )
    response = client.post(
        reverse("content_studio:generate"),
        {"content_type": "roulette.question", "count": 1, "deck_code": "B"},
    )
    assert response.status_code == 302
    draft = ContentDraft.objects.get()
    assert draft.status == "pending"

    response = client.get(reverse("content_studio:draft", args=[draft.pk]))
    assert response.status_code == 200

    response = client.post(
        reverse("content_studio:draft", args=[draft.pk]),
        {
            "action": "approve",
            "payload_json": json.dumps(draft.payload),
            "review_note": "",
        },
    )
    assert response.status_code == 302
    draft.refresh_from_db()
    assert draft.status == "published"
    assert Question.objects.filter(text="Wann hast du dich zuletzt neugierig gefühlt?").exists()


def test_content_import_command_publishes_curated_pack(tmp_path):
    admin = make_platform_admin()
    pack = {
        "packs": {
            "roulette.question": [
                {
                    "deck_code": "C",
                    "text": "Würdest du gern eine Szene nur mit einem einzigen Satz beginnen?",
                }
            ]
        }
    }
    path = tmp_path / "pack.json"
    path.write_text(json.dumps(pack), encoding="utf-8")
    call_command(
        "content_import",
        path=str(path),
        actor_username=admin.username,
        approve=True,
    )
    draft = ContentDraft.objects.get()
    assert draft.status == "published"
    assert Question.objects.filter(
        text="Würdest du gern eine Szene nur mit einem einzigen Satz beginnen?"
    ).exists()
