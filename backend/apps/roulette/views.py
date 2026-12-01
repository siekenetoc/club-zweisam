from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.cache import add_never_cache_headers
from django.views.decorators.http import require_POST

from apps.clubroom.models import Membership
from apps.clubroom.permissions import OWNER
from apps.core.live import fingerprint, is_htmx, live_response
from apps.proposals.forms import QuestionProposalForm
from apps.proposals.models import TARGET_SEPAREE
from apps.proposals.services import (
    can_propose,
    pending_proposals,
    proposals_version,
    visible_proposals,
)
from apps.roulette.forms import AnswerForm
from apps.roulette.models import (
    ANSWER_LABELS,
    DEAL_PROPOSED,
    DEAL_REVEALED,
    MODE_BLIND,
    MODE_CLASSIC,
    RESULT_NONE,
    Deck,
    Match,
    Round,
    SecretDeal,
)
from apps.roulette.services import (
    active_round_for,
    answer_is_locked,
    blind_opted_in_user_ids,
    both_owners_blind_opted_in,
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
    submit_guess,
    toggle_blind_opt_in,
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


def _round_questions(round_obj):
    links = list(round_obj.question_links.select_related("question").order_by("order"))
    if links:
        return [link.question for link in links]
    return list(round_obj.deck.questions.all())


def _round_question_or_404(round_obj, question_id):
    if round_obj.question_links.exists():
        return get_object_or_404(
            round_obj.question_links.select_related("question"), question_id=question_id
        ).question
    return get_object_or_404(round_obj.deck.questions.all(), pk=question_id)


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
    proposals_live_version = proposals_version(
        proposals=proposals,
        target=TARGET_SEPAREE,
        membership=membership,
        is_owner=is_owner,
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
            "proposals_live_version": proposals_live_version,
            "proposal_target": TARGET_SEPAREE,
            "blind_opted": request.user.id in blind_opted_in_user_ids(clubroom),
            "blind_ready": both_owners_blind_opted_in(clubroom),
        },
    )


@login_required
@require_POST
def start(request, deck_id):
    membership = _membership_or_denied(request, "roulette")
    deck = get_object_or_404(Deck, pk=deck_id)
    try:
        round_obj = start_round(
            clubroom=membership.clubroom,
            deck=deck,
            user=request.user,
            mode=request.POST.get("mode", MODE_CLASSIC),
        )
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


@login_required
@require_POST
def blind_opt_in(request):
    membership = _membership_or_denied(request, "roulette")
    enabled = request.POST.get("enabled") == "1"
    try:
        ready = toggle_blind_opt_in(
            clubroom=membership.clubroom, user=request.user, enabled=enabled
        )
    except ValidationError as exc:
        for message in exc.messages:
            messages.error(request, message)
    else:
        if enabled:
            messages.success(
                request,
                (
                    "Blind-Modus erlaubt."
                    if not ready
                    else "Beide haben zugestimmt. Blind-Runden sind möglich."
                ),
            )
        else:
            messages.success(request, "Blind-Modus-Opt-in widerrufen.")
    return redirect("roulette:index")


@login_required
@require_POST
def guess(request, round_pk, question_id):
    membership = _membership_or_denied(request, "roulette")
    round_obj = _round_for_membership(round_pk, membership)
    question = _round_question_or_404(round_obj, question_id)
    try:
        submit_guess(
            round_obj=round_obj,
            question=question,
            user=request.user,
            guess=request.POST.get("guess", ""),
        )
    except ValidationError as exc:
        for message in exc.messages:
            messages.error(request, message)
    else:
        messages.success(request, "Tipp gespeichert.")
    if is_htmx(request):
        state = _state_for_question(round_obj, request.user, question)
        return render(
            request,
            _status_response_template(round_obj),
            {"round": round_obj, "state": state},
        )
    return redirect(f"{reverse('roulette:round', kwargs={'pk': round_obj.pk})}#frage-{question.pk}")


def _build_states(round_obj, user):
    questions = _round_questions(round_obj)
    own_answers = {answer.question_id: answer for answer in round_obj.answers.filter(user=user)}
    is_blind = round_obj.mode == MODE_BLIND
    blind_guesses = (
        {(guess.question_id, guess.guesser_id): guess for guess in round_obj.guesses.all()}
        if is_blind
        else {}
    )
    blind_reveals = (
        {reveal.question_id: reveal for reveal in round_obj.blind_reveals.all()} if is_blind else {}
    )
    blind_answers = {}
    if is_blind:
        for answer in round_obj.answers.select_related("user"):
            blind_answers.setdefault(answer.question_id, {})[answer.user_id] = answer
    blind_partner = (
        round_obj.clubroom.active_memberships()
        .filter(role=OWNER)
        .exclude(user=user)
        .select_related("user")
        .first()
    )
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
            "own_deleted": bool(own and own.is_deleted),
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
            "is_blind": is_blind,
            "blind_guess": blind_guesses.get((question.id, user.id)),
            "blind_reveal": blind_reveals.get(question.id),
            "blind_can_guess": bool(is_blind and round_obj.is_active and own),
            "blind_waiting": False,
            "blind_correct": None,
            "blind_result": None,
            "blind_partner_label": None,
            "blind_own_label": None,
            "blind_partner_name": blind_partner.user.display_label if blind_partner else "",
        }
        if is_blind:
            guess = blind_guesses.get((question.id, user.id))
            reveal = blind_reveals.get(question.id)
            state["blind_can_guess"] = bool(
                round_obj.is_active
                and own
                and not own.is_boundary
                and guess is None
                and reveal is None
            )
            state["blind_guess_label"] = ANSWER_LABELS.get(guess.guess) if guess else None
            state["blind_waiting"] = bool(own and guess and not reveal)
            if reveal is not None:
                answers = blind_answers.get(question.id, {})
                own_answer = answers.get(user.id)
                partner_answer = next(
                    (answer for answer in answers.values() if answer.user_id != user.id),
                    None,
                )
                state["blind_own_label"] = (
                    ANSWER_LABELS.get(own_answer.answer) if own_answer else None
                )
                state["blind_partner_label"] = (
                    ANSWER_LABELS.get(partner_answer.answer) if partner_answer else None
                )
                state["blind_result"] = reveal.get_result_display()
                state["blind_correct"] = bool(
                    guess and partner_answer and guess.guess == partner_answer.answer
                )
                state["blind_waiting"] = False
                state["can_release"] = False
                state["is_released"] = False
            if own and own.is_boundary:
                state["blind_can_guess"] = False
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


def _state_for_question(round_obj, user, question):
    return next(
        item for item in _build_states(round_obj, user) if item["question"].pk == question.pk
    )


def _card_template(round_obj) -> str:
    return (
        "roulette/_blind_question_card.html"
        if round_obj.mode == MODE_BLIND
        else "roulette/_question_card.html"
    )


def _card_response_template(round_obj) -> str:
    return (
        "roulette/_blind_card_response.html"
        if round_obj.mode == MODE_BLIND
        else "roulette/_question_card_response.html"
    )


def _status_response_template(round_obj) -> str:
    return (
        "roulette/_blind_status_response.html"
        if round_obj.mode == MODE_BLIND
        else "roulette/_status_response.html"
    )


def _deal_context(round_obj, user):
    if round_obj.mode == MODE_BLIND:
        return {"deal": None, "deal_candidates": None, "deal_reveal": None}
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
    candidates = deal_candidates(round_obj, user) if deal is None else None
    return {
        "deal": deal,
        "deal_candidates": candidates,
        "deal_reveal": deal_reveal_for(deal, user) if deal else None,
    }


def round_detail(request, pk):
    membership = _membership_or_denied(request, "roulette")
    round_obj = _round_for_membership(pk, membership)
    resolve_expired_deals(round_obj)
    states = _build_states(round_obj, request.user)
    pending_release_count = (
        0
        if round_obj.mode == MODE_BLIND
        else sum(1 for state in states if state["match"] and not state["is_released"])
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
            **_deal_context(round_obj, request.user),
        },
    )


@login_required
def round_live(request, pk):
    membership = _membership_or_denied(request, "roulette")
    round_obj = _round_for_membership(pk, membership)
    resolve_expired_deals(round_obj)
    states = _build_states(round_obj, request.user)
    version = fingerprint(
        round_obj.answers.all(),
        round_obj.matches.all(),
        SecretDeal.objects.filter(round=round_obj),
        round_obj.guesses.all(),
        round_obj.blind_reveals.all(),
        extra=f"{round_obj.ended_at}:{request.user.pk}",
    )
    if request.GET.get("v") != version and round_obj.ended_at is not None:
        response = HttpResponse(status=200)
        response["HX-Refresh"] = "true"
        add_never_cache_headers(response)
        response["Vary"] = "Cookie"
        return response
    return live_response(
        request,
        template="roulette/_round_live.html",
        context={
            "round": round_obj,
            "states": states,
            **_deal_context(round_obj, request.user),
        },
        version=version,
    )


@login_required
@require_POST
def answer(request, round_pk, question_id):
    membership = _membership_or_denied(request, "roulette")
    round_obj = _round_for_membership(round_pk, membership)
    question = _round_question_or_404(round_obj, question_id)
    form = AnswerForm(request.POST)
    htmx = is_htmx(request)
    if not form.is_valid():
        if htmx:
            state = _state_for_question(round_obj, request.user, question)
            return render(
                request,
                _card_response_template(round_obj),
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
            state = _state_for_question(round_obj, request.user, question)
            return render(
                request,
                _card_response_template(round_obj),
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
        messages.success(request, "Antwort gespeichert.")
        state = _state_for_question(round_obj, request.user, question)
        return render(
            request,
            _card_response_template(round_obj),
            {"round": round_obj, "state": state, "answer_saved": True},
        )
    messages.success(request, "Antwort gespeichert.")
    return redirect(f"{reverse('roulette:round', kwargs={'pk': round_obj.pk})}#frage-{question.pk}")


@login_required
@require_POST
def release(request, pk):
    membership = _membership_or_denied(request, "roulette")
    match = get_object_or_404(
        Match.objects.select_related("round", "question"),
        pk=pk,
        round__clubroom=membership.clubroom,
    )
    htmx = is_htmx(request)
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
    if htmx:
        state = _state_for_question(match.round, request.user, match.question)
        return render(
            request,
            _status_response_template(match.round),
            {"round": match.round, "state": state},
        )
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


def _render_deal_region(request, round_obj):
    return render(
        request,
        "roulette/_deal_region_response.html",
        {"round": round_obj, **_deal_context(round_obj, request.user)},
    )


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
    if is_htmx(request):
        return _render_deal_region(request, round_obj)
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
    if is_htmx(request):
        return _render_deal_region(request, deal.round)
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
    if is_htmx(request):
        return _render_deal_region(request, deal.round)
    return redirect("roulette:round", pk=deal.round_id)
