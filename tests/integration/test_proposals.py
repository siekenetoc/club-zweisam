import pytest
from django.urls import reverse

from apps.accounts.models import User
from apps.clubroom.models import Membership
from apps.clubroom.permissions import GUEST, MODERATOR, OWNER
from apps.clubroom.services import create_clubroom
from apps.preferences.models import POLARITY_LIKE, PreferenceQuestion
from apps.proposals.models import (
    STATUS_ACCEPTED,
    STATUS_DEFERRED,
    STATUS_PENDING,
    STATUS_REJECTED,
    TARGET_PREFERENCES,
    TARGET_SEPAREE,
    QuestionProposal,
)
from apps.roulette.models import Deck, Question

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


def propose(client, target, text, polarity=""):
    return client.post(
        reverse("proposals:create", kwargs={"target": target}),
        {"text": text, "polarity": polarity},
    )


def decide(client, proposal, decision):
    return client.post(
        reverse("proposals:decide", kwargs={"pk": proposal.pk, "decision": decision})
    )


def test_two_owner_acceptance_adds_custom_separee_deck(client):
    clubroom, anna, bea = make_room()
    client.force_login(anna)
    response = propose(client, TARGET_SEPAREE, "Wobei fühlst du dich am wohlsten?")
    assert response.status_code == 302
    proposal = QuestionProposal.objects.get()
    assert proposal.status == STATUS_PENDING

    client.force_login(anna)
    decide(client, proposal, "accept")
    proposal.refresh_from_db()
    assert proposal.status == STATUS_PENDING

    client.force_login(bea)
    decide(client, proposal, "accept")
    proposal.refresh_from_db()
    assert proposal.status == STATUS_ACCEPTED
    deck = Deck.objects.get(clubroom=clubroom, code="EIGENE")
    assert deck.questions.filter(text="Wobei fühlst du dich am wohlsten?").exists()
    assert not Question.objects.filter(text__icontains="wohlsten").exclude(deck=deck).exists()


def test_veto_and_deferred_reopen(client):
    clubroom, anna, bea = make_room()
    proposal = QuestionProposal.objects.create(
        clubroom=clubroom,
        proposed_by=bea,
        target=TARGET_SEPAREE,
        text="Welche kleine Geste magst du?",
    )
    client.force_login(anna)
    decide(client, proposal, "reject")
    proposal.refresh_from_db()
    assert proposal.status == STATUS_REJECTED

    deferred = QuestionProposal.objects.create(
        clubroom=clubroom,
        proposed_by=bea,
        target=TARGET_SEPAREE,
        text="Was möchtest du später ausprobieren?",
    )
    decide(client, deferred, "defer")
    client.force_login(bea)
    decide(client, deferred, "defer")
    deferred.refresh_from_db()
    assert deferred.status == STATUS_DEFERRED

    client.force_login(anna)
    response = client.post(reverse("proposals:reopen", kwargs={"pk": deferred.pk}))
    assert response.status_code == 302
    deferred.refresh_from_db()
    assert deferred.status == STATUS_PENDING
    assert deferred.decisions.count() == 0


def test_preference_proposal_adds_clubroom_question(client):
    clubroom, anna, bea = make_room()
    client.force_login(anna)
    response = propose(
        client,
        TARGET_PREFERENCES,
        "Was magst du auf keinen Fall beim Frühstück?",
        POLARITY_LIKE,
    )
    assert response.status_code == 302
    proposal = QuestionProposal.objects.get()
    decide(client, proposal, "accept")
    client.force_login(bea)
    decide(client, proposal, "accept")
    question = PreferenceQuestion.objects.get(key=f"custom-{proposal.pk}")
    assert question.clubroom == clubroom
    assert question.polarity == POLARITY_LIKE
    assert question.is_active


def test_guest_cannot_propose_even_with_module_access(client):
    clubroom, anna, _ = make_room()
    guest = User.objects.create_user(
        username="gast", email="gast@example.com", password="sehr-geheim-1234"
    )
    Membership.objects.create(
        clubroom=clubroom,
        user=guest,
        role=GUEST,
        module_permissions={"roulette": True},
    )
    client.force_login(guest)
    response = propose(client, TARGET_SEPAREE, "Darf ich das vorschlagen?")
    assert response.status_code == 403


def test_moderator_with_module_access_can_propose(client):
    clubroom, anna, _ = make_room()
    moderator = User.objects.create_user(
        username="moderator", email="moderator@example.com", password="sehr-geheim-1234"
    )
    Membership.objects.create(
        clubroom=clubroom,
        user=moderator,
        role=MODERATOR,
        module_permissions={"roulette": True},
    )
    client.force_login(moderator)
    response = propose(client, TARGET_SEPAREE, "Welche Frage fehlt euch?")
    assert response.status_code == 302
    assert QuestionProposal.objects.filter(proposed_by=moderator, status=STATUS_PENDING).exists()
