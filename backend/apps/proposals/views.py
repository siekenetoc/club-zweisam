from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.clubroom.models import Membership
from apps.clubroom.permissions import OWNER
from apps.core.live import is_htmx, live_response
from apps.proposals.forms import QuestionProposalForm
from apps.proposals.models import (
    DECISION_ACCEPT,
    DECISION_DEFER,
    DECISION_REJECT,
    TARGET_PREFERENCES,
    TARGET_SEPAREE,
    QuestionProposal,
)
from apps.proposals.services import (
    can_propose,
    decide_proposal,
    pending_proposals,
    proposals_version,
    reopen_proposal,
    visible_proposals,
)

TARGET_URLS = {
    TARGET_SEPAREE: "roulette:index",
    TARGET_PREFERENCES: "preferences:index",
}


def _membership(request) -> Membership:
    membership = (
        Membership.objects.filter(
            user=request.user,
            revoked_at__isnull=True,
            clubroom__deleted_at__isnull=True,
        )
        .select_related("clubroom")
        .first()
    )
    if membership is None:
        raise PermissionDenied("Kein Clubraum.")
    return membership


def _redirect_for(target: str):
    return redirect(TARGET_URLS.get(target, "lounge:index"))


def _context(membership, user, target):
    is_owner = membership.role == OWNER
    proposals = (
        pending_proposals(clubroom=membership.clubroom, target=target)
        if is_owner
        else visible_proposals(
            clubroom=membership.clubroom,
            user=user,
            target=target,
            is_owner=False,
        )
    )
    version = proposals_version(
        proposals=proposals,
        target=target,
        membership=membership,
        is_owner=is_owner,
    )
    return {
        "proposal_target": target,
        "proposal_form": (
            QuestionProposalForm(target=target) if can_propose(membership, target) else None
        ),
        "proposals": proposals,
        "is_owner": is_owner,
        "proposals_live_version": version,
    }


def _render(request, membership, target):
    return render(request, "includes/proposals.html", _context(membership, request.user, target))


@login_required
def live(request, target: str):
    membership = _membership(request)
    if target not in TARGET_URLS:
        raise PermissionDenied("Unbekanntes Ziel.")
    context = _context(membership, request.user, target)
    return live_response(
        request,
        template="includes/proposals.html",
        context=context,
        version=context["proposals_live_version"],
    )


@login_required
@require_POST
def create(request, target: str):
    membership = _membership(request)
    if target not in TARGET_URLS or not can_propose(membership, target):
        raise PermissionDenied("Kein Zugriff auf dieses Modul.")
    form = QuestionProposalForm(request.POST, target=target)
    if not form.is_valid():
        for error in form.errors.values():
            for message in error:
                messages.error(request, message)
        if is_htmx(request):
            return _render(request, membership, target)
        return _redirect_for(target)
    QuestionProposal.objects.create(
        clubroom=membership.clubroom,
        proposed_by=request.user,
        target=target,
        text=form.cleaned_data["text"],
        polarity=form.cleaned_data.get("polarity", ""),
    )
    messages.success(request, "Vorschlag eingereicht. Beide Hauptmitglieder entscheiden.")
    if is_htmx(request):
        return _render(request, membership, target)
    return _redirect_for(target)


@login_required
@require_POST
def decide(request, pk: int, decision: str):
    membership = _membership(request)
    if membership.role != OWNER:
        raise PermissionDenied("Nur Hauptmitglieder entscheiden.")
    proposal = get_object_or_404(QuestionProposal, pk=pk, clubroom=membership.clubroom)
    if decision not in {DECISION_ACCEPT, DECISION_REJECT, DECISION_DEFER}:
        raise PermissionDenied("Unbekannte Entscheidung.")
    try:
        decide_proposal(proposal=proposal, owner=membership, decision=decision)
    except ValidationError as exc:
        for message in exc.messages:
            messages.error(request, message)
    else:
        messages.success(request, "Entscheidung gespeichert.")
    if is_htmx(request):
        return _render(request, membership, proposal.target)
    return _redirect_for(proposal.target)


@login_required
@require_POST
def reopen(request, pk: int):
    membership = _membership(request)
    if membership.role != OWNER:
        raise PermissionDenied("Nur Hauptmitglieder entscheiden.")
    proposal = get_object_or_404(QuestionProposal, pk=pk, clubroom=membership.clubroom)
    try:
        reopen_proposal(proposal=proposal, owner=membership)
    except ValidationError as exc:
        for message in exc.messages:
            messages.error(request, message)
    else:
        messages.success(request, "Vorschlag ist wieder offen.")
    if is_htmx(request):
        return _render(request, membership, proposal.target)
    return _redirect_for(proposal.target)
