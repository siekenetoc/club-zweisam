from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from apps.clubroom.models import Membership
from apps.clubroom.permissions import GUEST, OWNER
from apps.preferences.forms import PreferenceAnswerForm
from apps.preferences.models import PreferenceAnswer, PreferenceQuestion
from apps.preferences.services import (
    next_unanswered_question,
    partner_answers,
    progress_for,
    question_for_key,
)
from apps.proposals.forms import QuestionProposalForm
from apps.proposals.models import TARGET_PREFERENCES
from apps.proposals.services import (
    can_propose,
    pending_proposals,
    proposals_version,
    visible_proposals,
)


def _member(request) -> Membership:
    membership = (
        Membership.objects.filter(
            user=request.user,
            revoked_at__isnull=True,
            clubroom__deleted_at__isnull=True,
        )
        .select_related("clubroom")
        .first()
    )
    if (
        membership is None
        or membership.role == GUEST
        or not membership.has_module_access("preferences")
    ):
        raise PermissionDenied("Kein Zugriff auf Vorlieben.")
    return membership


def _question_from_id(value):
    try:
        question_id = int(value)
    except (TypeError, ValueError):
        return None
    return PreferenceQuestion.objects.filter(pk=question_id, is_active=True).first()


def _render(
    request,
    membership,
    *,
    question=None,
    form=None,
    requested_key: str | None = None,
):
    clubroom = membership.clubroom
    if question is None and requested_key:
        question = question_for_key(requested_key, clubroom)
        if question is None:
            question = next_unanswered_question(clubroom=clubroom, user=request.user)
    if question is None:
        question = next_unanswered_question(clubroom=clubroom, user=request.user)
    if form is None:
        form = (
            PreferenceAnswerForm(initial={"question_id": question.pk})
            if question is not None
            else None
        )
    answers = (
        PreferenceAnswer.objects.filter(clubroom=clubroom, user=request.user)
        .select_related("question")
        .order_by("question_id")
    )
    editing = bool(
        question is not None
        and PreferenceAnswer.objects.filter(
            clubroom=clubroom, user=request.user, question=question
        ).exists()
    )
    is_owner = membership.role == OWNER
    proposal_form = (
        QuestionProposalForm(target=TARGET_PREFERENCES)
        if can_propose(membership, TARGET_PREFERENCES)
        else None
    )
    proposals = (
        pending_proposals(clubroom=clubroom, target=TARGET_PREFERENCES)
        if is_owner
        else visible_proposals(
            clubroom=clubroom,
            user=request.user,
            target=TARGET_PREFERENCES,
            is_owner=False,
        )
    )
    proposals_live_version = proposals_version(
        proposals=proposals,
        target=TARGET_PREFERENCES,
        membership=membership,
        is_owner=is_owner,
    )
    return render(
        request,
        "preferences/index.html",
        {
            "clubroom": clubroom,
            "question": question,
            "form": form,
            "answers": answers,
            "editing": editing,
            "progress": progress_for(clubroom=clubroom, user=request.user),
            "partner_answer_count": partner_answers(clubroom=clubroom, user=request.user).count(),
            "is_owner": is_owner,
            "proposal_form": proposal_form,
            "proposals": proposals,
            "proposals_live_version": proposals_live_version,
            "proposal_target": TARGET_PREFERENCES,
        },
    )


@login_required
def index(request):
    membership = _member(request)
    requested_key = request.GET.get("frage")
    return _render(request, membership, requested_key=requested_key)


@login_required
@require_POST
def answer(request):
    membership = _member(request)
    form = PreferenceAnswerForm(request.POST)
    if form.is_valid():
        question = form.cleaned_data["question_id"]
        PreferenceAnswer.objects.update_or_create(
            clubroom=membership.clubroom,
            user=request.user,
            question=question,
            defaults={
                "polarity": question.polarity,
                "answer": form.cleaned_data["answer"],
            },
        )
        if membership.role == "owner":
            from apps.profiles.services import maybe_complete_onboarding

            maybe_complete_onboarding(clubroom=membership.clubroom, user=request.user)
        messages.success(request, "Vorliebe gespeichert.")
        return redirect("preferences:index")
    question = _question_from_id(request.POST.get("question_id"))
    return _render(request, membership, question=question, form=form)
