from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from apps.clubroom.models import Membership
from apps.clubroom.permissions import OWNER
from apps.proposals.forms import QuestionProposalForm
from apps.proposals.models import TARGET_SEPAREE
from apps.proposals.services import can_propose, pending_proposals, visible_proposals
from apps.roulette.forms import AnswerForm
from apps.roulette.models import (
    ANSWER_LABELS,
    DEAL_PROPOSED,
    DEAL_REVEALED,
    RESULT_NONE,
    Deck,
    Match,
    Round,
    SecretDeal,
)
from apps.roulette.services import (
    active_round_for,
    answer_is_locked,
    both_owners_opted_in,
    cancel_deal,
    deal_candidates,
    deal_reveal_for,
    end_round,
    opt_in,
    opted_in_user_ids,
    propose_deal,
    purge_expired_answers,
    release_match,
    resolve_expired_deals,
    respond_deal,
    start_round,
    submit_answer,
)


def _membership_or_denied(request, module: str) -> Membership:
    membership = (
        Membership.objects.filter(
            user=request.user,
            revoked_at__isnull=True,
            clubroom__deleted_at__isnull=True,
        )
        .select_related("clubroom")
        .first()
    )
    if membership is None or not membership.has_module_access(module):
        raise PermissionDenied("Kein Zugriff auf dieses Modul.")
    return membership


def _round_for_membership(pk: int, membership: Membership) -> Round:
    return get_object_or_404(
        Round.objects.select_related("deck", "started_by", "clubroom"),
        pk=pk,
        clubroom=membership.clubroom,
    )


def index(request):
    membership = _membership_or_denied(request, "roulette")
    clubroom = membership.clubroom
    purge_expired_answers()
    active_round = active_round_for(clubroom)
    decks = []
    for deck in Deck.objects.filter(Q(clubroom__isnull=True) | Q(clubroom=clubroom)):
        opted = both_owners_opted_in(clubroom, deck)
        decks.append(
            {
                "deck": deck,
                "opted": opted,
                "own_opted": request.user.id in opted_in_user_ids(clubroom, deck),
                "can_start": not deck.requires_opt_in or opted,
            }
        )
    is_owner = membership.role == OWNER
    proposal_form = (
        QuestionProposalForm(target=TARGET_SEPAREE)
        if can_propose(membership, TARGET_SEPAREE)
        else None
    )
    proposals = (
        pending_proposals(clubroom=clubroom, target=TARGET_SEPAREE)
        if is_owner
        else visible_proposals(
            clubroom=clubroom,
            user=request.user,
            target=TARGET_SEPAREE,
            is_owner=False,
        )
    )
    return render(
        request,
        "roulette/index.html",
        {
            "clubroom": clubroom,
            "active_round": active_round,
            "decks": decks,
            "is_owner": is_owner,
            "proposal_form": proposal_form,
            "proposals": proposals,
            "proposal_target": TARGET_SEPAREE,
        },
    )


@login_required
@require_POST
def start(request, deck_id):
    membership = _membership_or_denied(request, "roulette")
    deck = get_object_or_404(Deck, pk=deck_id)
    try:
        round_obj = start_round(clubroom=membership.clubroom, deck=deck, user=request.user)
    except ValidationError as exc:
        for message in exc.messages:
            messages.error(request, message)
        return redirect("roulette:index")
    return redirect("roulette:round", pk=round_obj.pk)


@login_required
@require_POST
def opt_in_deck(request, deck_id):
    membership = _membership_or_denied(request, "roulette")
    deck = get_object_or_404(Deck, pk=deck_id)
    try:
        opt_in(clubroom=membership.clubroom, deck=deck, user=request.user)
    except ValidationError as exc:
        for message in exc.messages:
            messages.error(request, message)
    else:
        messages.success(request, f"Opt-in für Deck {deck.code} gespeichert.")
    return redirect("roulette:index")


def _build_states(round_obj, user):
    questions = list(round_obj.deck.questions.all())
    own_answers = {answer.question_id: answer for answer in round_obj.answers.filter(user=user)}
    matches = {
        match.question_id: match
        for match in round_obj.matches.select_related("user_a", "user_b", "question")
    }
    revealed_question_ids = [
        question_id
        for question_id, match in matches.items()
        if match.is_released and match.result != RESULT_NONE
    ]
    answers_by_question: dict[int, dict[int, object]] = {}
    for answer in round_obj.answers.filter(question_id__in=revealed_question_ids).select_related(
        "user"
    ):
        answers_by_question.setdefault(answer.question_id, {})[answer.user_id] = answer

    states = []
    for question in questions:
        own = own_answers.get(question.id)
        match = matches.get(question.id)
        state = {
            "question": question,
            "own": own,
            "own_label": ANSWER_LABELS.get(own.answer) if own else None,
            "match": match,
            "own_released": bool(match and match.released_by(user)),
            "own_locked": bool(own and answer_is_locked(own)),
            "is_released": bool(match and match.is_released),
            "result_label": None,
            "boundary_respected": False,
            "partner_label": None,
            "partner_name": None,
            "answers_deleted": False,
            "waiting_for_partner": bool(own and not match),
            "can_release": bool(
                match
                and round_obj.is_active
                and not match.is_released
                and not match.released_by(user)
            ),
        }
        if match is not None:
            partner = match.user_b if match.user_a_id == user.id else match.user_a
            state["partner_name"] = partner.display_label
            if match.is_released:
                state["result_label"] = (
                    "Kein Match" if match.result == RESULT_NONE else match.get_result_display()
                )
                state["boundary_respected"] = match.has_boundary
                if match.result != RESULT_NONE:
                    other_id = match.user_b_id if match.user_a_id == user.id else match.user_a_id
                    other_answer = answers_by_question.get(question.id, {}).get(other_id)
                    own_answer = answers_by_question.get(question.id, {}).get(user.id)
                    state["answers_deleted"] = bool(
                        (own_answer and own_answer.is_deleted)
                        or (other_answer and other_answer.is_deleted)
                    )
                    if other_answer and not other_answer.is_deleted:
                        state["partner_label"] = ANSWER_LABELS.get(other_answer.answer)
                    if own_answer and not own_answer.is_deleted:
                        state["own_label"] = ANSWER_LABELS.get(own_answer.answer)
        states.append(state)
    return states


def round_detail(request, pk):
    membership = _membership_or_denied(request, "roulette")
    round_obj = _round_for_membership(pk, membership)
    resolve_expired_deals(round_obj)
    states = _build_states(round_obj, request.user)
    deal = (
        SecretDeal.objects.filter(round=round_obj, status__in=[DEAL_PROPOSED, DEAL_REVEALED])
        .select_related(
            "proposed_by",
            "offered_answer__question",
            "offered_answer__user",
            "requested_answer__question",
            "requested_answer__user",
        )
        .first()
    )
    candidates = deal_candidates(round_obj, request.user) if deal is None else None
    deal_reveal = deal_reveal_for(deal, request.user) if deal else None
    pending_release_count = sum(
        1 for state in states if state["match"] and not state["is_released"]
    )
    return render(
        request,
        "roulette/round.html",
        {
            "clubroom": membership.clubroom,
            "round": round_obj,
            "states": states,
            "form": AnswerForm(),
            "pending_release_count": pending_release_count,
            "deal": deal,
            "deal_candidates": candidates,
            "deal_reveal": deal_reveal,
        },
    )


@login_required
@require_POST
def answer(request, round_pk, question_id):
    membership = _membership_or_denied(request, "roulette")
    round_obj = _round_for_membership(round_pk, membership)
    question = get_object_or_404(round_obj.deck.questions.all(), pk=question_id)
    form = AnswerForm(request.POST)
    htmx = request.headers.get("HX-Request") == "true"
    if not form.is_valid():
        if htmx:
            state = next(
                item
                for item in _build_states(round_obj, request.user)
                if item["question"].pk == question.pk
            )
            return render(
                request,
                "roulette/_question_card.html",
                {
                    "round": round_obj,
                    "state": state,
                    "answer_error": "Bitte eine gültige Antwort wählen.",
                },
            )
        messages.error(request, "Bitte eine gültige Antwort wählen.")
        return redirect(
            f"{reverse('roulette:round', kwargs={'pk': round_obj.pk})}#frage-{question.pk}"
        )
    try:
        submit_answer(
            round_obj=round_obj,
            question=question,
            user=request.user,
            answer=form.cleaned_data["answer"],
            is_boundary=form.cleaned_data["is_boundary"],
        )
    except ValidationError as exc:
        if htmx:
            state = next(
                item
                for item in _build_states(round_obj, request.user)
                if item["question"].pk == question.pk
            )
            return render(
                request,
                "roulette/_question_card.html",
                {
                    "round": round_obj,
                    "state": state,
                    "answer_error": exc.messages[0],
                },
            )
        for message in exc.messages:
            messages.error(request, message)
        return redirect(
            f"{reverse('roulette:round', kwargs={'pk': round_obj.pk})}#frage-{question.pk}"
        )
    if htmx:
        state = next(
            item
            for item in _build_states(round_obj, request.user)
            if item["question"].pk == question.pk
        )
        return render(
            request,
            "roulette/_question_card.html",
            {"round": round_obj, "state": state, "answer_saved": True},
        )
    messages.success(request, "Antwort gespeichert.")
    return redirect(f"{reverse('roulette:round', kwargs={'pk': round_obj.pk})}#frage-{question.pk}")


@login_required
@require_POST
def release(request, pk):
    membership = _membership_or_denied(request, "roulette")
    match = get_object_or_404(Match, pk=pk, round__clubroom=membership.clubroom)
    try:
        released = release_match(match=match, user=request.user)
    except ValidationError as exc:
        for message in exc.messages:
            messages.error(request, message)
    else:
        if released.is_released:
            messages.success(request, "Beide haben freigegeben.")
        else:
            messages.success(request, "Freigabe gespeichert. Warte auf dein Gegenüber.")
    return redirect("roulette:round", pk=match.round_id)


@login_required
@require_POST
def close_round(request, pk):
    membership = _membership_or_denied(request, "roulette")
    round_obj = _round_for_membership(pk, membership)
    try:
        end_round(round_obj=round_obj, user=request.user)
    except ValidationError as exc:
        for message in exc.messages:
            messages.error(request, message)
    else:
        messages.success(request, "Runde beendet. Antworten wurden gelöscht, Matches bleiben.")
    return redirect("roulette:index")


@login_required
@require_POST
def deal_propose(request, round_pk):
    membership = _membership_or_denied(request, "roulette")
    round_obj = _round_for_membership(round_pk, membership)
    try:
        propose_deal(
            round_obj=round_obj,
            user=request.user,
            offered_answer_id=request.POST.get("offered_answer"),
            requested_answer_id=request.POST.get("requested_answer"),
        )
    except ValidationError as exc:
        for message in exc.messages:
            messages.error(request, message)
    else:
        messages.success(
            request, "Deal angeboten. Deine Antwort bleibt bis zur Entscheidung reserviert."
        )
    return redirect("roulette:round", pk=round_obj.pk)


@login_required
@require_POST
def deal_respond(request, pk):
    membership = _membership_or_denied(request, "roulette")
    deal = get_object_or_404(SecretDeal, pk=pk, round__clubroom=membership.clubroom)
    try:
        respond_deal(deal=deal, user=request.user, action=request.POST.get("action", ""))
    except ValidationError as exc:
        for message in exc.messages:
            messages.error(request, message)
    else:
        messages.success(request, "Deal beantwortet.")
    return redirect("roulette:round", pk=deal.round_id)


@login_required
@require_POST
def deal_cancel(request, pk):
    membership = _membership_or_denied(request, "roulette")
    deal = get_object_or_404(SecretDeal, pk=pk, round__clubroom=membership.clubroom)
    try:
        cancel_deal(deal=deal, user=request.user)
    except ValidationError as exc:
        for message in exc.messages:
            messages.error(request, message)
    else:
        messages.success(request, "Deal abgesagt.")
    return redirect("roulette:round", pk=deal.round_id)
