import pytest
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import User
from apps.clubroom.models import Membership
from apps.clubroom.permissions import OWNER
from apps.clubroom.services import create_clubroom
from apps.deep_talk.models import TalkNote
from apps.deep_talk.services import end_session, start_session
from apps.feed.models import (
    EVENT_CHECKIN_CREATED,
    EVENT_MATCH_RELEASED,
    EVENT_WISH_SHARED,
    Notification,
)
from apps.feed.services import record_event
from apps.lounge.models import CheckIn
from apps.messaging.models import KIND_QUICK, KIND_SYSTEM, Message
from apps.proposals.models import TARGET_SEPAREE, QuestionProposal
from apps.roulette.models import AnswerGuess, BlindModeOptIn, Deck, SecretAnswer, SecretDeal
from apps.roulette.services import release_match, start_round, submit_answer
from apps.vitrine.models import SOURCE_MATCH, Commonality
from apps.wishes.services import create_wish, respond_to_wish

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


def answer_both_and_release(clubroom, anna, bea):
    round_obj = start_round(
        clubroom=clubroom,
        deck=Deck.objects.get(code="A"),
        user=anna,
    )
    question = round_obj.deck.questions.get(order=1)
    submit_answer(
        round_obj=round_obj,
        question=question,
        user=anna,
        answer="ja",
        is_boundary=False,
    )
    submit_answer(
        round_obj=round_obj,
        question=question,
        user=bea,
        answer="ja",
        is_boundary=False,
    )
    match = round_obj.matches.get(question=question)
    release_match(match=match, user=anna)
    release_match(match=match, user=bea)
    return round_obj, question, match


def test_vitrine_live_returns_partial_and_204(client):
    clubroom, anna, bea = make_two_owners()
    _round, question, _match = answer_both_and_release(clubroom, anna, bea)

    client.force_login(anna)
    url = reverse("vitrine:live")
    response = client.get(url)
    assert response.status_code == 200
    assert question.text in response.content.decode()
    version = response.context["live_version"]

    unchanged = client.get(url, {"v": version})
    assert unchanged.status_code == 204

    Commonality.objects.filter(source_type=SOURCE_MATCH).delete()
    changed = client.get(url, {"v": version})
    assert changed.status_code == 200


def test_roulette_round_live_returns_status_and_204(client):
    clubroom, anna, bea = make_two_owners()
    round_obj = start_round(clubroom=clubroom, deck=Deck.objects.get(code="A"), user=anna)
    question = round_obj.deck.questions.get(order=1)
    submit_answer(
        round_obj=round_obj,
        question=question,
        user=anna,
        answer="ja",
        is_boundary=False,
    )
    submit_answer(
        round_obj=round_obj,
        question=question,
        user=bea,
        answer="ja",
        is_boundary=False,
    )

    client.force_login(anna)
    url = reverse("roulette:round_live", kwargs={"pk": round_obj.pk})
    response = client.get(url)
    assert response.status_code == 200
    assert "Beide haben geantwortet" in response.content.decode()
    version = response.context["live_version"]
    assert client.get(url, {"v": version}).status_code == 204


def test_header_live_shows_unseen_notification_and_seen_is_idempotent(client):
    clubroom, anna, bea = make_two_owners()
    notification = Notification.objects.create(
        user=anna,
        clubroom=clubroom,
        event_type=EVENT_CHECKIN_CREATED,
        delivered_at=timezone.now(),
        link_path="/lounge/",
    )

    client.force_login(anna)
    url = reverse("core:header_live")
    response = client.get(url)
    assert response.status_code == 200
    assert "Check-in" in response.content.decode()
    version = response.context["live_version"]
    assert client.get(url, {"v": version}).status_code == 204

    seen_url = reverse("feed:notice_seen")
    assert client.post(seen_url, {"id": notification.pk}).status_code == 204
    notification.refresh_from_db()
    assert notification.seen_at is not None
    assert client.post(seen_url, {"id": notification.pk}).status_code == 204


def test_messaging_live_marks_read_and_returns_204(client):
    clubroom, anna, bea = make_two_owners()
    message = Message.objects.create(clubroom=clubroom, sender=bea, body="Hallo Anna")

    client.force_login(anna)
    url = reverse("messaging:live")
    response = client.get(url)
    assert response.status_code == 200
    assert "Hallo Anna" in response.content.decode()
    message.refresh_from_db()
    assert message.read_at is not None
    version = response.context["live_version"]
    assert client.get(url, {"v": version}).status_code == 204


def test_chat_send_htmx_returns_thread_partial(client):
    clubroom, anna, bea = make_two_owners()
    client.force_login(anna)
    response = client.post(
        reverse("messaging:index"),
        {"body": "Neue Nachricht"},
        HTTP_HX_REQUEST="true",
    )
    assert response.status_code == 200
    assert "Neue Nachricht" in response.content.decode()
    assert Message.objects.filter(clubroom=clubroom, sender=anna, kind="text").exists()


def test_checkin_htmx_returns_partial_without_redirect(client):
    clubroom, anna, bea = make_two_owners()
    client.force_login(anna)
    response = client.post(
        reverse("lounge:check_in"),
        {"mood": 4, "energy": 3, "closeness": 5},
        HTTP_HX_REQUEST="true",
    )
    assert response.status_code == 200
    assert "Stimmung 4/5" in response.content.decode()
    assert "Check-in gespeichert" in response.content.decode()
    assert CheckIn.objects.filter(clubroom=clubroom, user=anna).exists()


def test_unseen_notifications_are_not_toasted_before_delivery(client):
    clubroom, anna, bea = make_two_owners()
    Notification.objects.create(
        user=anna,
        clubroom=clubroom,
        event_type=EVENT_CHECKIN_CREATED,
        delivered_at=None,
        link_path="/lounge/",
    )
    client.force_login(anna)
    response = client.get(reverse("core:header_live"))
    assert response.status_code == 200
    assert "Check-in" not in response.content.decode()


def test_match_release_creates_chat_notice_and_notification_link():
    clubroom, anna, bea = make_two_owners()
    answer_both_and_release(clubroom, anna, bea)

    notice = Message.objects.filter(clubroom=clubroom, kind=KIND_SYSTEM).latest("id")
    assert notice.body == "Gemeinsamkeit freigegeben."
    assert notice.link_path == "/gemeinsamkeiten/"
    assert notice.link_label == "Ansehen"

    notification = Notification.objects.get(user=anna, event_type=EVENT_MATCH_RELEASED)
    assert notification.link_path == "/gemeinsamkeiten/"


def test_targeted_wish_event_uses_deep_link_and_does_not_leak_chat_notice():
    clubroom, anna, bea = make_two_owners()
    event = record_event(
        clubroom=clubroom,
        event_type=EVENT_WISH_SHARED,
        actor=anna,
        target_type="wishes.wish",
        target_id=42,
        notify_user_ids=[bea.pk],
    )
    assert event is not None
    notification = Notification.objects.get(user=bea, event_type=EVENT_WISH_SHARED)
    assert notification.link_path == "/wuensche/42/"
    assert not Message.objects.filter(clubroom=clubroom, kind=KIND_SYSTEM).exists()


def test_answer_form_uses_change_trigger(client):
    clubroom, anna, bea = make_two_owners()
    round_obj = start_round(clubroom=clubroom, deck=Deck.objects.get(code="A"), user=anna)
    client.force_login(anna)
    html = client.get(reverse("roulette:round", kwargs={"pk": round_obj.pk})).content.decode()
    assert 'hx-trigger="change, submit"' in html


def test_answer_htmx_saves_and_returns_card(client):
    clubroom, anna, bea = make_two_owners()
    round_obj = start_round(clubroom=clubroom, deck=Deck.objects.get(code="A"), user=anna)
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
    saved = SecretAnswer.objects.get(round=round_obj, question=question, user=anna)
    assert saved.answer == "ja"
    assert "Gespeichert" in response.content.decode()


def test_release_htmx_returns_updated_status(client):
    clubroom, anna, bea = make_two_owners()
    round_obj = start_round(clubroom=clubroom, deck=Deck.objects.get(code="A"), user=anna)
    question = round_obj.deck.questions.get(order=1)
    submit_answer(round_obj=round_obj, question=question, user=anna, answer="ja", is_boundary=False)
    submit_answer(round_obj=round_obj, question=question, user=bea, answer="ja", is_boundary=False)
    match = round_obj.matches.get(question=question)

    client.force_login(anna)
    response = client.post(
        reverse("roulette:release", kwargs={"pk": match.pk}),
        HTTP_HX_REQUEST="true",
    )

    assert response.status_code == 200
    assert "Freigabe" in response.content.decode()
    match.refresh_from_db()
    assert match.released_by_a or match.released_by_b


def test_wish_respond_htmx_returns_detail_without_redirect(client):
    clubroom, anna, bea = make_two_owners()
    wish = create_wish(
        clubroom=clubroom,
        user=anna,
        wish_type="offen",
        title="Ein Abend ohne Plan",
        body="Nur wir zwei.",
        category="",
        intensity=2,
        timeframe="offen",
        is_private=False,
    )
    client.force_login(bea)

    response = client.post(
        reverse("wishes:respond", kwargs={"pk": wish.pk}),
        {"action": "accept", "note": ""},
        HTTP_HX_REQUEST="true",
    )

    assert response.status_code == 200
    wish.refresh_from_db()
    assert wish.status == "agreed"
    assert (
        "Antwort gespeichert" in response.content.decode()
        or "Antworten" in response.content.decode()
    )


def test_proposal_decide_htmx_returns_region(client):
    clubroom, anna, bea = make_two_owners()
    proposal = QuestionProposal.objects.create(
        clubroom=clubroom,
        proposed_by=bea,
        target=TARGET_SEPAREE,
        text="Was macht euch neugierig?",
    )
    client.force_login(anna)

    response = client.post(
        reverse("proposals:decide", kwargs={"pk": proposal.pk, "decision": "accept"}),
        HTTP_HX_REQUEST="true",
    )

    assert response.status_code == 200
    assert 'id="proposals-region"' in response.content.decode()
    proposal.refresh_from_db()
    assert proposal.decisions.filter(owner=anna, decision="accept").exists()


def test_deal_propose_and_respond_htmx(client):
    clubroom, anna, bea = make_two_owners()
    round_obj = start_round(clubroom=clubroom, deck=Deck.objects.get(code="A"), user=anna)
    question = round_obj.deck.questions.get(order=1)
    second_question = round_obj.deck.questions.get(order=2)
    submit_answer(round_obj=round_obj, question=question, user=anna, answer="ja", is_boundary=False)
    submit_answer(
        round_obj=round_obj, question=question, user=bea, answer="nein", is_boundary=False
    )
    submit_answer(
        round_obj=round_obj, question=second_question, user=anna, answer="ja", is_boundary=False
    )
    submit_answer(
        round_obj=round_obj, question=second_question, user=bea, answer="ja", is_boundary=False
    )
    own = SecretAnswer.objects.get(round=round_obj, question=question, user=anna)
    requested = SecretAnswer.objects.get(round=round_obj, question=second_question, user=bea)

    client.force_login(anna)
    response = client.post(
        reverse("roulette:deal_propose", kwargs={"round_pk": round_obj.pk}),
        {"offered_answer": own.pk, "requested_answer": requested.pk},
        HTTP_HX_REQUEST="true",
    )
    assert response.status_code == 200
    assert 'id="deal-region"' in response.content.decode()
    deal = SecretDeal.objects.get(round=round_obj)
    assert deal.status == "proposed"

    client.force_login(bea)
    response = client.post(
        reverse("roulette:deal_respond", kwargs={"pk": deal.pk}),
        {"action": "accept"},
        HTTP_HX_REQUEST="true",
    )
    assert response.status_code == 200
    deal.refresh_from_db()
    assert deal.status == "revealed"


def test_blind_guess_htmx_returns_status(client):
    clubroom, anna, bea = make_two_owners()
    BlindModeOptIn.objects.create(clubroom=clubroom, user=anna)
    BlindModeOptIn.objects.create(clubroom=clubroom, user=bea)
    round_obj = start_round(
        clubroom=clubroom,
        deck=Deck.objects.get(code="A"),
        user=anna,
        mode="blind",
    )
    question = round_obj.deck.questions.get(order=1)
    submit_answer(round_obj=round_obj, question=question, user=anna, answer="ja", is_boundary=False)
    submit_answer(
        round_obj=round_obj, question=question, user=bea, answer="nein", is_boundary=False
    )

    client.force_login(anna)
    response = client.post(
        reverse(
            "roulette:guess",
            kwargs={"round_pk": round_obj.pk, "question_id": question.pk},
        ),
        {"guess": "nein"},
        HTTP_HX_REQUEST="true",
    )

    assert response.status_code == 200
    assert 'id="status-' in response.content.decode()
    assert AnswerGuess.objects.filter(round=round_obj, question=question, guesser=anna).exists()


def test_wish_fulfill_and_confirm_htmx(client):
    clubroom, anna, bea = make_two_owners()
    wish = create_wish(
        clubroom=clubroom,
        user=anna,
        wish_type="offen",
        title="Gemeinsamer Abend",
        body="Zeit nur für uns.",
        category="",
        intensity=2,
        timeframe="offen",
        is_private=False,
    )
    respond_to_wish(wish=wish, user=bea, action="accept", note="")

    client.force_login(anna)
    response = client.post(
        reverse("wishes:fulfill", kwargs={"pk": wish.pk}),
        HTTP_HX_REQUEST="true",
    )
    assert response.status_code == 200
    wish.refresh_from_db()
    assert wish.status == "pending"

    client.force_login(bea)
    response = client.post(
        reverse("wishes:confirm", kwargs={"pk": wish.pk}),
        HTTP_HX_REQUEST="true",
    )
    assert response.status_code == 200
    wish.refresh_from_db()
    assert wish.status == "confirmed"


def test_chat_quick_and_delete_htmx(client):
    clubroom, anna, bea = make_two_owners()
    client.force_login(anna)
    response = client.post(
        reverse("messaging:quick"),
        {"quick_key": "herz"},
        HTTP_HX_REQUEST="true",
    )
    assert response.status_code == 200
    quick = Message.objects.get(clubroom=clubroom, sender=anna, kind=KIND_QUICK)
    assert quick.quick_key == "herz"

    response = client.post(
        reverse("messaging:delete", kwargs={"pk": quick.pk}),
        HTTP_HX_REQUEST="true",
    )
    assert response.status_code == 200
    quick.refresh_from_db()
    assert quick.deleted_at is not None


def test_wish_share_and_decide_htmx(client):
    clubroom, anna, bea = make_two_owners()
    wish = create_wish(
        clubroom=clubroom,
        user=anna,
        wish_type="offen",
        title="Privater Wunsch",
        body="Nur für mich.",
        category="",
        intensity=2,
        timeframe="offen",
        is_private=True,
    )
    client.force_login(anna)
    response = client.post(
        reverse("wishes:share", kwargs={"pk": wish.pk}),
        HTTP_HX_REQUEST="true",
    )
    assert response.status_code == 200
    wish.refresh_from_db()
    assert wish.status == "placed"

    respond_to_wish(wish=wish, user=bea, action="partial", note="Teilweise gern.")
    client.force_login(anna)
    response = client.post(
        reverse("wishes:decide", kwargs={"pk": wish.pk}),
        {"accept": "1"},
        HTTP_HX_REQUEST="true",
    )
    assert response.status_code == 200
    wish.refresh_from_db()
    assert wish.status == "agreed"


def test_proposal_create_and_reopen_htmx(client):
    clubroom, anna, bea = make_two_owners()
    client.force_login(bea)
    response = client.post(
        reverse("proposals:create", kwargs={"target": TARGET_SEPAREE}),
        {"text": "Was macht euch neugierig?"},
        HTTP_HX_REQUEST="true",
    )
    assert response.status_code == 200
    proposal = QuestionProposal.objects.get(clubroom=clubroom, target=TARGET_SEPAREE)
    assert 'id="proposals-region"' in response.content.decode()

    proposal.status = "deferred"
    proposal.save(update_fields=["status", "updated_at"])
    client.force_login(anna)
    response = client.post(
        reverse("proposals:reopen", kwargs={"pk": proposal.pk}),
        HTTP_HX_REQUEST="true",
    )
    assert response.status_code == 200
    proposal.refresh_from_db()
    assert proposal.status == "pending"


def test_deep_talk_state_live_updates_when_partner_ends(client):
    clubroom, anna, bea = make_two_owners()
    session = start_session(clubroom=clubroom, user=anna, mode="talk")

    client.force_login(bea)
    url = reverse("deep_talk:state_live", kwargs={"pk": session.pk})
    response = client.get(url)
    assert response.status_code == 200
    assert "Sitzung beenden" in response.content.decode()
    old_version = response.context["live_version"]

    end_session(session=session, user=anna)

    changed = client.get(url, {"v": old_version})
    assert changed.status_code == 200
    html = changed.content.decode()
    assert "Diese Sitzung ist beendet" in html
    assert 'id="talk-status"' in html
    assert 'hx-swap-oob="outerHTML"' in html
    assert 'id="talk-note-composer" hx-swap-oob="outerHTML"' in html
    new_version = changed.context["live_version"]
    assert client.get(url, {"v": new_version}).status_code == 204


def test_deep_talk_index_live_reflects_active_and_ended_session(client):
    clubroom, anna, bea = make_two_owners()
    session = start_session(clubroom=clubroom, user=anna, mode="talk")

    client.force_login(bea)
    url = reverse("deep_talk:index_live")
    response = client.get(url)
    assert response.status_code == 200
    assert "Wartende Sessions" in response.content.decode()
    old_version = response.context["live_version"]

    end_session(session=session, user=anna)

    changed = client.get(url, {"v": old_version})
    assert changed.status_code == 200
    assert "Kein aktiver Deep Talk" in changed.content.decode()


def test_deep_talk_timeout_and_resume_htmx(client):
    clubroom, anna, bea = make_two_owners()
    session = start_session(clubroom=clubroom, user=anna, mode="talk")
    client.force_login(bea)

    response = client.post(
        reverse("deep_talk:timeout", kwargs={"pk": session.pk}),
        HTTP_HX_REQUEST="true",
    )
    assert response.status_code == 200
    assert "Time-out aktiv" in response.content.decode()

    response = client.post(
        reverse("deep_talk:resume", kwargs={"pk": session.pk}),
        HTTP_HX_REQUEST="true",
    )
    assert response.status_code == 200
    assert "Time-out aktiv" not in response.content.decode()


def test_deep_talk_prompt_and_note_htmx(client):
    clubroom, anna, bea = make_two_owners()
    session = start_session(clubroom=clubroom, user=anna, mode="talk")
    prompt = session.prompts.first()
    client.force_login(bea)

    response = client.post(
        reverse(
            "deep_talk:toggle_prompt",
            kwargs={"pk": session.pk, "prompt_id": prompt.pk},
        ),
        HTTP_HX_REQUEST="true",
    )
    assert response.status_code == 200
    prompt.refresh_from_db()
    assert prompt.answered is True
    assert "Wieder öffnen" in response.content.decode()

    response = client.post(
        reverse("deep_talk:note_add", kwargs={"pk": session.pk}),
        {"text": "Wichtiger Punkt"},
        HTTP_HX_REQUEST="true",
    )
    assert response.status_code == 200
    assert "Wichtiger Punkt" in response.content.decode()
    note = TalkNote.objects.get(session=session, author=bea)

    response = client.post(
        reverse(
            "deep_talk:note_delete",
            kwargs={"pk": session.pk, "note_id": note.pk},
        ),
        HTTP_HX_REQUEST="true",
    )
    assert response.status_code == 200
    note.refresh_from_db()
    assert note.deleted_at is not None


def test_deep_talk_pages_render_live_pollers(client):
    clubroom, anna, bea = make_two_owners()
    session = start_session(clubroom=clubroom, user=anna, mode="talk")
    client.force_login(bea)

    index_html = client.get(reverse("deep_talk:index")).content.decode()
    assert 'id="live-talk-index"' in index_html
    session_html = client.get(
        reverse("deep_talk:session", kwargs={"pk": session.pk})
    ).content.decode()
    assert 'id="live-talk-state"' in session_html
    assert 'id="live-talk-content"' in session_html


def test_pages_render_live_pollers(client):
    clubroom, anna, bea = make_two_owners()
    round_obj = start_round(clubroom=clubroom, deck=Deck.objects.get(code="A"), user=anna)
    wish = create_wish(
        clubroom=clubroom,
        user=anna,
        wish_type="offen",
        title="Ein Abend ohne Plan",
        body="Nur wir zwei.",
        category="",
        intensity=2,
        timeframe="offen",
        is_private=False,
    )
    client.force_login(anna)

    assert 'id="live-vitrine"' in client.get(reverse("vitrine:index")).content.decode()
    assert 'id="live-wishes"' in client.get(reverse("wishes:index")).content.decode()
    assert 'id="live-chat"' in client.get(reverse("messaging:index")).content.decode()
    assert 'id="live-barometer"' in client.get(reverse("lounge:index")).content.decode()
    assert 'id="proposals-region"' in client.get(reverse("roulette:index")).content.decode()
    assert 'id="proposals-region"' in client.get(reverse("preferences:index")).content.decode()
    assert client.get(reverse("wishes:detail", kwargs={"pk": wish.pk})).status_code == 200
    assert (
        client.get(reverse("proposals:live", kwargs={"target": TARGET_SEPAREE})).status_code == 200
    )
    round_page = client.get(reverse("roulette:round", kwargs={"pk": round_obj.pk}))
    assert 'id="live-round"' in round_page.content.decode()


@override_settings(LIVE_UPDATES_ENABLED=False)
def test_live_pollers_respect_feature_flag(client):
    clubroom, anna, bea = make_two_owners()
    client.force_login(anna)
    html = client.get(reverse("vitrine:index")).content.decode()
    assert 'id="live-vitrine"' in html
    assert 'hx-trigger="every' not in html


def test_safe_mode_suppresses_chat_notice_and_queues_notification():
    clubroom, anna, bea = make_two_owners()
    bea.is_safe_mode_active = True
    bea.save(update_fields=["is_safe_mode_active"])
    before = Message.objects.filter(clubroom=clubroom, kind=KIND_SYSTEM).count()

    record_event(
        clubroom=clubroom,
        event_type=EVENT_MATCH_RELEASED,
        actor=anna,
        target_type="roulette.match",
        target_id=7,
    )

    assert Message.objects.filter(clubroom=clubroom, kind=KIND_SYSTEM).count() == before
    notification = Notification.objects.get(user=bea, event_type=EVENT_MATCH_RELEASED)
    assert notification.queued_during_safe_mode is True
    assert notification.delivered_at is None
