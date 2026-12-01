from datetime import timedelta

import pytest
from django.core.exceptions import ValidationError
from django.db import connection
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import User
from apps.clubroom.models import Membership
from apps.clubroom.permissions import GUEST, OWNER
from apps.clubroom.services import create_clubroom
from apps.roulette.models import (
    MODE_BLIND,
    RESULT_FULL,
    RESULT_NONE,
    RESULT_PARTIAL,
    AnswerGuess,
    BlindReveal,
    Deck,
    Match,
    SecretAnswer,
)
from apps.roulette.services import (
    answer_is_locked,
    both_owners_opted_in,
    deal_candidates,
    deal_reveal_for,
    end_round,
    opt_in,
    propose_deal,
    purge_expired_answers,
    release_match,
    respond_deal,
    start_round,
    submit_answer,
    submit_guess,
    toggle_blind_opt_in,
)
from apps.vitrine.models import Commonality

pytestmark = pytest.mark.django_db


def make_two_owners():
    anna = User.objects.create_user(
        username="anna", email="anna@example.com", password="sehr-geheim-1234"
    )
    bea = User.objects.create_user(
        username="bea", email="bea@example.com", password="sehr-geheim-1234"
    )
    clubroom = create_clubroom(user=anna, name="Unser Raum", safe_word="Anker")
    Membership.objects.create(clubroom=clubroom, user=bea, role=OWNER)
    return clubroom, anna, bea


def start_deck(clubroom, user, code="A"):
    return start_round(clubroom=clubroom, deck=Deck.objects.get(code=code), user=user)


def answer(round_obj, user, code="A", order=1, value="ja", boundary=False):
    question = round_obj.deck.questions.get(order=order)
    return submit_answer(
        round_obj=round_obj,
        question=question,
        user=user,
        answer=value,
        is_boundary=boundary,
    )


def test_seed_contains_four_decks_and_extra_questions():
    assert Deck.objects.filter(clubroom__isnull=True).count() == 4
    assert sum(deck.questions.count() for deck in Deck.objects.filter(clubroom__isnull=True)) == 48
    assert Deck.objects.get(code="D").requires_opt_in is True
    assert Deck.objects.get(code="A").requires_opt_in is False


def test_deck_d_requires_opt_in_from_both():
    clubroom, anna, bea = make_two_owners()
    deck = Deck.objects.get(code="D")
    opt_in(clubroom=clubroom, deck=deck, user=anna)
    assert both_owners_opted_in(clubroom, deck) is False
    with pytest.raises(ValidationError):
        start_round(clubroom=clubroom, deck=deck, user=anna)

    opt_in(clubroom=clubroom, deck=deck, user=bea)
    assert both_owners_opted_in(clubroom, deck) is True
    round_obj = start_round(clubroom=clubroom, deck=deck, user=anna)
    assert round_obj.deck == deck


def test_answer_is_encrypted_at_rest():
    clubroom, anna, bea = make_two_owners()
    round_obj = start_deck(clubroom, anna)
    answer(round_obj, anna, value="ja")
    with connection.cursor() as cursor:
        cursor.execute("SELECT answer FROM roulette_secretanswer WHERE user_id = %s", [anna.id])
        stored = cursor.fetchone()[0]
    assert stored.startswith("enc:v1:")
    assert "ja" != stored
    assert SecretAnswer.objects.get(user=anna).answer == "ja"


def test_partial_match_is_symmetric_after_release(client):
    clubroom, anna, bea = make_two_owners()
    round_obj = start_deck(clubroom, anna)
    answer(round_obj, anna, value="ja")
    answer(round_obj, bea, value="vielleicht")
    match = Match.objects.get(round=round_obj)
    assert match.result == RESULT_PARTIAL
    assert match.released_at is None

    client.force_login(anna)
    before_url = reverse("roulette:round", kwargs={"pk": round_obj.pk})
    before_response = client.get(before_url)
    before_state = next(
        state for state in before_response.context["states"] if state["question"].order == 1
    )
    assert before_state["partner_label"] is None
    assert before_state["result_label"] is None

    release_match(match=match, user=anna)
    assert Commonality.objects.count() == 0
    release_match(match=match, user=bea)
    match.refresh_from_db()
    assert match.released_at is not None
    assert Commonality.objects.count() == 1

    client.force_login(anna)
    anna_state = next(
        state for state in client.get(before_url).context["states"] if state["question"].order == 1
    )
    client.force_login(bea)
    bea_state = next(
        state for state in client.get(before_url).context["states"] if state["question"].order == 1
    )
    for state in (anna_state, bea_state):
        assert state["result_label"] == "Teilweiser Match"
        assert {state["own_label"], state["partner_label"]} == {"Ja", "Vielleicht"}
    assert anna_state["own_label"] == "Ja"
    assert bea_state["own_label"] == "Vielleicht"


def test_full_match_creates_commonality_in_vitrine(client):
    clubroom, anna, bea = make_two_owners()
    round_obj = start_deck(clubroom, anna)
    answer(round_obj, anna, value="ja")
    answer(round_obj, bea, value="ja")
    match = Match.objects.get(round=round_obj)
    assert match.result == RESULT_FULL
    release_match(match=match, user=anna)
    release_match(match=match, user=bea)

    client.force_login(anna)
    response = client.get(reverse("vitrine:index"))
    content = response.content.decode()
    assert response.status_code == 200
    assert round_obj.deck.questions.get(order=1).text in content
    assert "Vollständiger Match" in content
    assert "Deine Antwort" not in content
    commonality = Commonality.objects.get()
    assert commonality.answer_a == "ja"
    assert commonality.answer_b == "ja"
    assert content.count("Ja") >= 2


def test_boundary_is_respected_and_never_revealed(client):
    clubroom, anna, bea = make_two_owners()
    round_obj = start_deck(clubroom, anna)
    answer(round_obj, anna, value="ja", boundary=True)
    answer(round_obj, bea, value="ja")
    match = Match.objects.get(round=round_obj)
    assert match.result == RESULT_NONE
    assert match.has_boundary is True

    release_match(match=match, user=anna)
    release_match(match=match, user=bea)
    client.force_login(bea)
    content = client.get(reverse("roulette:round", kwargs={"pk": round_obj.pk})).content.decode()
    assert "Grenze respektiert" in content
    assert "Kein Match" in content
    assert "Antwort von" not in content
    assert Commonality.objects.count() == 0


def test_no_match_leaks_nothing_after_release(client):
    clubroom, anna, bea = make_two_owners()
    round_obj = start_deck(clubroom, anna)
    answer(round_obj, anna, value="nein")
    answer(round_obj, bea, value="ja")
    match = Match.objects.get(round=round_obj)
    assert match.result == RESULT_NONE
    release_match(match=match, user=anna)
    release_match(match=match, user=bea)

    client.force_login(bea)
    content = client.get(reverse("roulette:round", kwargs={"pk": round_obj.pk})).content.decode()
    assert "Kein Match" in content
    assert "Antwort von" not in content
    assert Commonality.objects.count() == 0


def test_release_by_one_keeps_content_hidden(client):
    clubroom, anna, bea = make_two_owners()
    round_obj = start_deck(clubroom, anna)
    answer(round_obj, anna, value="ja")
    answer(round_obj, bea, value="vielleicht")
    match = Match.objects.get(round=round_obj)
    release_match(match=match, user=anna)

    client.force_login(anna)
    response = client.get(reverse("roulette:round", kwargs={"pk": round_obj.pk}))
    state = next(state for state in response.context["states"] if state["question"].order == 1)
    assert state["result_label"] is None
    assert state["partner_label"] is None
    assert state["own_released"] is True


def test_answers_can_be_changed_and_invalid_answers_are_rejected():
    clubroom, anna, bea = make_two_owners()
    round_obj = start_deck(clubroom, anna)
    answer(round_obj, anna, value="ja")
    answer(round_obj, anna, value="nein")
    assert SecretAnswer.objects.get(round=round_obj, user=anna).answer == "nein"
    with pytest.raises(ValidationError):
        answer(round_obj, bea, value="unsinn")
    other_question = Deck.objects.get(code="B").questions.get(order=1)
    with pytest.raises(ValidationError):
        submit_answer(
            round_obj=round_obj,
            question=other_question,
            user=bea,
            answer="ja",
            is_boundary=False,
        )


def test_non_owner_cannot_access_roulette_or_vitrine(client):
    clubroom, anna, bea = make_two_owners()
    guest = User.objects.create_user(
        username="gast", email="gast@example.com", password="sehr-geheim-1234"
    )
    Membership.objects.create(clubroom=clubroom, user=guest, role=GUEST)
    client.force_login(guest)
    assert client.get(reverse("roulette:index")).status_code == 403
    assert client.get(reverse("vitrine:index")).status_code == 403


def test_round_end_deletes_answers_but_keeps_match_and_commonality():
    clubroom, anna, bea = make_two_owners()
    round_obj = start_deck(clubroom, anna)
    answer(round_obj, anna, value="ja")
    answer(round_obj, bea, value="ja")
    match = Match.objects.get(round=round_obj)
    release_match(match=match, user=anna)
    release_match(match=match, user=bea)

    from apps.roulette.services import end_round

    end_round(round_obj=round_obj, user=anna)
    round_obj.refresh_from_db()
    assert round_obj.ended_at is not None
    for secret in SecretAnswer.objects.filter(round=round_obj):
        assert secret.answer == ""
        assert secret.deleted_at is not None
    assert Match.objects.filter(pk=match.pk).exists()
    assert Commonality.objects.count() == 1


def test_purge_removes_old_answers_and_non_matches():
    clubroom, anna, bea = make_two_owners()
    round_obj = start_deck(clubroom, anna)
    answer(round_obj, anna, value="nein", order=1)
    answer(round_obj, bea, value="ja", order=1)
    none_match = Match.objects.get(round=round_obj)

    answer(round_obj, anna, value="ja", order=2)
    answer(round_obj, bea, value="ja", order=2)
    full_match = Match.objects.get(round=round_obj, question__order=2)

    old = timezone.now() - timedelta(days=31)
    SecretAnswer.objects.update(created_at=old)
    Match.objects.update(created_at=old)

    result = purge_expired_answers()
    assert result["cleared_answers"] == 4
    assert result["deleted_non_matches"] == 1
    assert not Match.objects.filter(pk=none_match.pk).exists()
    assert Match.objects.filter(pk=full_match.pk).exists()
    assert all(
        secret.answer == "" and secret.deleted_at is not None
        for secret in SecretAnswer.objects.all()
    )


def test_htmx_answer_returns_question_card_without_page_reload(client):
    clubroom, anna, _ = make_two_owners()
    round_obj = start_deck(clubroom, anna)
    question = round_obj.deck.questions.get(order=1)
    client.force_login(anna)
    response = client.post(
        reverse(
            "roulette:answer",
            kwargs={"round_pk": round_obj.pk, "question_id": question.pk},
        ),
        {"answer": "ja"},
        HTTP_HX_REQUEST="true",
    )
    assert response.status_code == 200
    content = response.content.decode()
    assert f'id="frage-{question.pk}"' in content
    assert "<html" not in content
    assert "Gespeichert" in content
    assert SecretAnswer.objects.get(round=round_obj, user=anna).answer == "ja"


def test_changing_released_answer_resets_release_and_removes_commonality():
    clubroom, anna, bea = make_two_owners()
    round_obj = start_deck(clubroom, anna)
    answer(round_obj, anna, value="ja")
    answer(round_obj, bea, value="ja")
    match = Match.objects.get(round=round_obj)
    release_match(match=match, user=anna)
    release_match(match=match, user=bea)
    assert Commonality.objects.count() == 1

    answer(round_obj, anna, value="nein")
    match.refresh_from_db()
    assert match.released_at is None
    assert match.released_by_a is False
    assert match.released_by_b is False
    assert Commonality.objects.count() == 0


def test_custom_deck_question_reaches_commonality_after_release(client):
    from apps.roulette.models import DEFAULT_MATCH_RULE, Question

    clubroom, anna, bea = make_two_owners()
    deck = Deck.objects.create(
        clubroom=clubroom,
        code="EIGENE",
        title="Eigene Fragen",
        description="Test",
        intensity=1,
    )
    question = Question.objects.create(
        deck=deck,
        order=1,
        text="Mögt ihr gemeinsame Spaziergänge?",
        answer_type="choice",
        match_rule=DEFAULT_MATCH_RULE,
    )
    round_obj = start_round(clubroom=clubroom, deck=deck, user=anna)
    answer(round_obj, anna, value="ja")
    answer(round_obj, bea, value="ja")
    match = Match.objects.get(round=round_obj, question=question)
    release_match(match=match, user=anna)
    release_match(match=match, user=bea)
    assert Commonality.objects.count() == 1
    client.force_login(bea)
    content = client.get(reverse("vitrine:index")).content.decode()
    assert "Mögt ihr gemeinsame Spaziergänge?" in content


def test_deal_reveals_one_answer_per_person_and_locks_answers():
    clubroom, anna, bea = make_two_owners()
    round_obj = start_deck(clubroom, anna)
    answer(round_obj, anna, value="ja")
    answer(round_obj, bea, value="nein")
    answer(round_obj, anna, value="vielleicht", order=2)
    answer(round_obj, bea, value="nein", order=2)
    candidates = deal_candidates(round_obj, anna)
    assert candidates["own"] and candidates["requested"]
    deal = propose_deal(
        round_obj=round_obj,
        user=anna,
        offered_answer_id=candidates["own"][0]["id"],
        requested_answer_id=candidates["requested"][1]["id"],
    )
    assert answer_is_locked(SecretAnswer.objects.get(pk=deal.offered_answer_id))
    with pytest.raises(ValidationError):
        answer(round_obj, anna, value="ja")

    respond_deal(deal=deal, user=bea, action="accept")
    deal.refresh_from_db()
    assert deal.status == "revealed"
    anna_view = deal_reveal_for(deal, anna)
    bea_view = deal_reveal_for(deal, bea)
    assert anna_view and bea_view
    assert anna_view["answer"] in {"Ja", "Nein", "Vielleicht"}
    assert bea_view["answer"] in {"Ja", "Nein", "Vielleicht"}

    with pytest.raises(ValidationError):
        propose_deal(
            round_obj=round_obj,
            user=anna,
            offered_answer_id=candidates["own"][0]["id"],
            requested_answer_id=candidates["requested"][0]["id"],
        )


def test_unreleased_match_hint_links_to_the_round(client):
    clubroom, anna, bea = make_two_owners()
    round_obj = start_deck(clubroom, anna)
    answer(round_obj, anna, value="ja")
    answer(round_obj, bea, value="ja")
    client.force_login(anna)
    response = client.get(reverse("vitrine:index"))
    content = response.content.decode()
    assert round_obj.deck.questions.get(order=1).text in content
    assert "Zur Runde und freigeben" in content
    assert f"/separee/runde/{round_obj.pk}/#frage-" in content


def test_blind_mode_requires_opt_in_and_reveals_after_both_guesses():
    clubroom, anna, bea = make_two_owners()
    deck = Deck.objects.get(code="A")
    with pytest.raises(ValidationError):
        start_round(clubroom=clubroom, deck=deck, user=anna, mode=MODE_BLIND)
    toggle_blind_opt_in(clubroom=clubroom, user=anna, enabled=True)
    toggle_blind_opt_in(clubroom=clubroom, user=bea, enabled=True)
    round_obj = start_round(clubroom=clubroom, deck=deck, user=anna, mode=MODE_BLIND)
    question = round_obj.deck.questions.get(order=1)
    answer(round_obj, anna, value="ja")
    answer(round_obj, bea, value="nein")
    assert not BlindReveal.objects.filter(round=round_obj, question=question).exists()
    submit_guess(round_obj=round_obj, question=question, user=anna, guess="nein")
    assert not BlindReveal.objects.filter(round=round_obj, question=question).exists()
    submit_guess(round_obj=round_obj, question=question, user=bea, guess="ja")
    reveal = BlindReveal.objects.get(round=round_obj, question=question)
    assert reveal.result == "none"
    assert AnswerGuess.objects.filter(round=round_obj, question=question).count() == 2
    assert Commonality.objects.count() == 0

    with pytest.raises(ValidationError):
        answer(round_obj, anna, value="ja")


def test_blind_opt_out_ends_round_and_clears_guesses():
    clubroom, anna, bea = make_two_owners()
    deck = Deck.objects.get(code="A")
    toggle_blind_opt_in(clubroom=clubroom, user=anna, enabled=True)
    toggle_blind_opt_in(clubroom=clubroom, user=bea, enabled=True)
    round_obj = start_round(clubroom=clubroom, deck=deck, user=anna, mode=MODE_BLIND)
    question = round_obj.deck.questions.get(order=1)
    answer(round_obj, anna, value="ja")
    answer(round_obj, bea, value="ja")
    submit_guess(round_obj=round_obj, question=question, user=anna, guess="ja")
    submit_guess(round_obj=round_obj, question=question, user=bea, guess="ja")
    assert BlindReveal.objects.filter(round=round_obj).exists()
    toggle_blind_opt_in(clubroom=clubroom, user=anna, enabled=False)
    round_obj.refresh_from_db()
    assert round_obj.ended_at is not None
    assert not AnswerGuess.objects.filter(round=round_obj).exists()
    assert not BlindReveal.objects.filter(round=round_obj).exists()


def test_blind_mode_blocks_deals():
    from apps.roulette.services import deal_candidates, propose_deal

    clubroom, anna, bea = make_two_owners()
    deck = Deck.objects.get(code="A")
    toggle_blind_opt_in(clubroom=clubroom, user=anna, enabled=True)
    toggle_blind_opt_in(clubroom=clubroom, user=bea, enabled=True)
    round_obj = start_round(clubroom=clubroom, deck=deck, user=anna, mode=MODE_BLIND)
    answer(round_obj, anna, value="ja")
    answer(round_obj, bea, value="ja")
    assert deal_candidates(round_obj, anna)["own"] == []
    with pytest.raises(ValidationError):
        propose_deal(
            round_obj=round_obj,
            user=anna,
            offered_answer_id=round_obj.answers.get(user=anna).pk,
            requested_answer_id=round_obj.answers.get(user=bea).pk,
        )


def test_blind_round_page_does_not_leak_before_reveal(client):
    clubroom, anna, bea = make_two_owners()
    deck = Deck.objects.get(code="A")
    toggle_blind_opt_in(clubroom=clubroom, user=anna, enabled=True)
    toggle_blind_opt_in(clubroom=clubroom, user=bea, enabled=True)
    round_obj = start_round(clubroom=clubroom, deck=deck, user=anna, mode=MODE_BLIND)
    question = round_obj.deck.questions.get(order=1)
    answer(round_obj, anna, value="ja")
    answer(round_obj, bea, value="nein")
    client.force_login(anna)
    content = client.get(reverse("roulette:round", kwargs={"pk": round_obj.pk})).content.decode()
    assert "Blind" in content
    assert "Antwort von" not in content
    assert "Dein Tipp" not in content
    submit_guess(round_obj=round_obj, question=question, user=anna, guess="nein")
    submit_guess(round_obj=round_obj, question=question, user=bea, guess="ja")
    content = client.get(reverse("roulette:round", kwargs={"pk": round_obj.pk})).content.decode()
    assert "Antwort von" in content
    assert "Richtig getippt" in content


def test_blind_htmx_answer_returns_guess_controls(client):
    clubroom, anna, bea = make_two_owners()
    deck = Deck.objects.get(code="A")
    toggle_blind_opt_in(clubroom=clubroom, user=anna, enabled=True)
    toggle_blind_opt_in(clubroom=clubroom, user=bea, enabled=True)
    round_obj = start_round(clubroom=clubroom, deck=deck, user=anna, mode=MODE_BLIND)
    question = round_obj.deck.questions.get(order=1)
    client.force_login(anna)
    response = client.post(
        reverse("roulette:answer", kwargs={"round_pk": round_obj.pk, "question_id": question.pk}),
        {"answer": "ja"},
        HTTP_HX_REQUEST="true",
    )
    assert response.status_code == 200
    content = response.content.decode()
    assert "Was antwortet" in content
    assert "Blind" in content
    assert "Antwort von" not in content


def test_ended_round_hides_questions_and_answers(client):
    clubroom, anna, _bea = make_two_owners()
    round_obj = start_deck(clubroom, anna)
    question = round_obj.deck.questions.get(order=1)
    answer(round_obj, anna, order=1, value="ja")
    end_round(round_obj=round_obj, user=anna)
    client.force_login(anna)

    response = client.get(reverse("roulette:round", kwargs={"pk": round_obj.pk}))
    content = response.content.decode()

    assert question.text not in content
    assert "Diese Runde ist beendet." in content
    assert "in späteren Runden erneut ausgespielt" in content
    assert "Deine Antwort: None" not in content


def test_deal_region_is_actionable_for_both_partners(client):
    clubroom, anna, bea = make_two_owners()
    round_obj = start_deck(clubroom, anna)
    answer(round_obj, anna, value="ja")
    answer(round_obj, bea, value="nein")
    answer(round_obj, anna, value="vielleicht", order=2)
    answer(round_obj, bea, value="nein", order=2)
    candidates = deal_candidates(round_obj, anna)
    propose_deal(
        round_obj=round_obj,
        user=anna,
        offered_answer_id=candidates["own"][0]["id"],
        requested_answer_id=candidates["requested"][1]["id"],
    )

    client.force_login(anna)
    proposer_view = client.get(reverse("roulette:round", kwargs={"pk": round_obj.pk}))
    assert "Deal absagen" in proposer_view.content.decode()

    client.force_login(bea)
    recipient_view = client.get(reverse("roulette:round", kwargs={"pk": round_obj.pk}))
    content = recipient_view.content.decode()
    assert "Annehmen" in content
    assert "Ablehnen" in content


def test_expired_deal_is_resolved_and_does_not_block_new_deal():
    clubroom, anna, bea = make_two_owners()
    round_obj = start_deck(clubroom, anna)
    answer(round_obj, anna, value="ja")
    answer(round_obj, bea, value="nein")
    answer(round_obj, anna, value="vielleicht", order=2)
    answer(round_obj, bea, value="nein", order=2)
    candidates = deal_candidates(round_obj, anna)

    deal = propose_deal(
        round_obj=round_obj,
        user=anna,
        offered_answer_id=candidates["own"][0]["id"],
        requested_answer_id=candidates["requested"][1]["id"],
    )
    deal.expires_at = timezone.now() - timedelta(minutes=1)
    deal.save(update_fields=["expires_at"])

    refreshed = deal_candidates(round_obj, anna)
    deal.refresh_from_db()
    assert deal.status == "expired"
    assert refreshed["own"] and refreshed["requested"]

    new_deal = propose_deal(
        round_obj=round_obj,
        user=anna,
        offered_answer_id=refreshed["own"][0]["id"],
        requested_answer_id=refreshed["requested"][1]["id"],
    )
    assert new_deal.pk != deal.pk


def test_round_page_does_not_render_duplicate_live_status(client):
    clubroom, anna, _bea = make_two_owners()
    round_obj = start_deck(clubroom, anna)
    client.force_login(anna)

    response = client.get(reverse("roulette:round", kwargs={"pk": round_obj.pk}))
    content = response.content.decode()
    question = round_obj.deck.questions.get(order=1)

    assert content.count(f'id="status-{question.pk}"') == 1
    assert content.count('id="deal-region"') == 1
