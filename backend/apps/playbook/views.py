from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.clubroom.models import Membership
from apps.clubroom.permissions import OWNER
from apps.playbook.forms import ChallengePlanForm, SecretMissionForm
from apps.playbook.models import (
    CATEGORY_CHOICES,
    Challenge,
    ChallengePlan,
    ChallengeRun,
    SecretMission,
)
from apps.playbook.services import (
    abort_run,
    active_run_for,
    both_owners_opted_in_stage3,
    cancel_plan,
    complete_mission,
    confirm_run,
    create_mission,
    daily_run_count,
    opt_in_stage3,
    pending_plans,
    propose_plan,
    respond_mission,
    respond_plan,
    revoke_opt_in_stage3,
    stage3_opted_in_user_ids,
    start_challenge,
    start_planned,
)


def _membership_or_denied(request) -> Membership:
    membership = (
        Membership.objects.filter(
            user=request.user,
            revoked_at__isnull=True,
            clubroom__deleted_at__isnull=True,
        )
        .select_related("clubroom")
        .first()
    )
    if membership is None or not membership.has_module_access("playbook"):
        raise PermissionDenied("Kein Zugriff auf das Playbook.")
    return membership


def index(request):
    membership = _membership_or_denied(request)
    clubroom = membership.clubroom
    active_run = active_run_for(clubroom)
    from apps.content_studio.services.rotation import ordered_for_clubroom

    challenges = ordered_for_clubroom(clubroom, "playbook.challenge")
    categories = []
    for code, label in CATEGORY_CHOICES:
        items = [challenge for challenge in challenges if challenge.category == code]
        if items:
            categories.append({"code": code, "label": label, "challenges": items})
    opted_ids = stage3_opted_in_user_ids(clubroom)
    from django.conf import settings

    limit = getattr(settings, "PLAYBOOK_DAILY_LIMIT", 3)
    return render(
        request,
        "playbook/index.html",
        {
            "clubroom": clubroom,
            "active_run": active_run,
            "categories": categories,
            "is_owner": membership.role == OWNER,
            "both_opted_in": both_owners_opted_in_stage3(clubroom),
            "own_opted_in": request.user.id in opted_ids,
            "daily_count": daily_run_count(clubroom),
            "daily_limit": limit,
            "plans": pending_plans(clubroom=clubroom, user=request.user),
        },
    )


@login_required
@require_POST
def start(request, challenge_id):
    membership = _membership_or_denied(request)
    challenge = get_object_or_404(Challenge, pk=challenge_id)
    try:
        run = start_challenge(clubroom=membership.clubroom, challenge=challenge, user=request.user)
    except ValidationError as exc:
        for message in exc.messages:
            messages.error(request, message)
        return redirect("playbook:index")
    return redirect("playbook:run", pk=run.pk)


def run_detail(request, pk):
    membership = _membership_or_denied(request)
    run = get_object_or_404(
        ChallengeRun.objects.select_related(
            "challenge", "clubroom", "started_by", "user_a", "user_b", "aborted_by"
        ),
        pk=pk,
        clubroom=membership.clubroom,
    )
    is_owner = membership.role == OWNER
    is_participant = request.user.id in {run.user_a_id, run.user_b_id}
    return render(
        request,
        "playbook/run.html",
        {
            "clubroom": membership.clubroom,
            "run": run,
            "is_owner": is_owner,
            "can_confirm": bool(
                is_owner
                and is_participant
                and run.is_active
                and not run.has_confirmed(request.user)
            ),
            "can_abort": bool(is_owner and is_participant and run.is_active),
            "confirmed": run.has_confirmed(request.user),
        },
    )


@login_required
@require_POST
def confirm(request, pk):
    membership = _membership_or_denied(request)
    run = get_object_or_404(ChallengeRun, pk=pk, clubroom=membership.clubroom)
    try:
        result = confirm_run(run=run, user=request.user)
    except ValidationError as exc:
        for message in exc.messages:
            messages.error(request, message)
    else:
        if result.is_completed:
            messages.success(request, "Challenge gemeinsam abgeschlossen.")
        else:
            messages.success(request, "Bestätigung gespeichert. Warte auf dein Gegenüber.")
    return redirect("playbook:run", pk=run.pk)


@login_required
@require_POST
def abort(request, pk):
    membership = _membership_or_denied(request)
    run = get_object_or_404(ChallengeRun, pk=pk, clubroom=membership.clubroom)
    try:
        abort_run(run=run, user=request.user)
    except ValidationError as exc:
        for message in exc.messages:
            messages.error(request, message)
    else:
        messages.success(request, "Challenge abgebrochen. Kein Punktverlust, kein Vorwurf.")
    return redirect("playbook:run", pk=run.pk)


@login_required
@require_POST
def opt_in(request):
    membership = _membership_or_denied(request)
    try:
        opt_in_stage3(clubroom=membership.clubroom, user=request.user)
    except ValidationError as exc:
        for message in exc.messages:
            messages.error(request, message)
    else:
        messages.success(request, "Opt-in für Stufe 3 gespeichert.")
    return redirect("playbook:index")


@login_required
@require_POST
def opt_out(request):
    membership = _membership_or_denied(request)
    try:
        revoke_opt_in_stage3(clubroom=membership.clubroom, user=request.user)
    except ValidationError as exc:
        for message in exc.messages:
            messages.error(request, message)
    else:
        messages.success(request, "Opt-in für Stufe 3 widerrufen.")
    return redirect("playbook:index")


@login_required
@require_POST
def plan(request, challenge_id):
    membership = _membership_or_denied(request)
    challenge = get_object_or_404(Challenge, pk=challenge_id)
    form = ChallengePlanForm(request.POST)
    if not form.is_valid():
        for error in form.errors.values():
            for message in error:
                messages.error(request, message)
        return redirect("playbook:index")
    try:
        propose_plan(
            clubroom=membership.clubroom,
            challenge=challenge,
            user=request.user,
            scheduled_for=form.cleaned_data["scheduled_for"],
        )
    except ValidationError as exc:
        for message in exc.messages:
            messages.error(request, message)
    else:
        messages.success(request, "Terminvorschlag gesendet.")
    return redirect("playbook:index")


@login_required
@require_POST
def respond_plan_view(request, pk, decision):
    membership = _membership_or_denied(request)
    plan = get_object_or_404(ChallengePlan, pk=pk, clubroom=membership.clubroom)
    try:
        respond_plan(plan=plan, user=request.user, accept=decision == "accept")
    except ValidationError as exc:
        for message in exc.messages:
            messages.error(request, message)
    else:
        messages.success(
            request, "Termin angenommen." if decision == "accept" else "Termin abgelehnt."
        )
    return redirect("playbook:index")


@login_required
@require_POST
def cancel_plan_view(request, pk):
    membership = _membership_or_denied(request)
    plan = get_object_or_404(ChallengePlan, pk=pk, clubroom=membership.clubroom)
    try:
        cancel_plan(plan=plan, user=request.user)
    except ValidationError as exc:
        for message in exc.messages:
            messages.error(request, message)
    else:
        messages.success(request, "Termin abgesagt.")
    return redirect("playbook:index")


@login_required
@require_POST
def start_plan_view(request, pk):
    membership = _membership_or_denied(request)
    plan = get_object_or_404(ChallengePlan, pk=pk, clubroom=membership.clubroom)
    try:
        run = start_planned(plan=plan, user=request.user)
    except ValidationError as exc:
        for message in exc.messages:
            messages.error(request, message)
        return redirect("playbook:index")
    return redirect("playbook:run", pk=run.pk)


@login_required
def missions(request):
    membership = _membership_or_denied(request)
    clubroom = membership.clubroom
    incoming = SecretMission.objects.filter(
        clubroom=clubroom, assigned_to=request.user, status__in=["pending", "accepted"]
    ).select_related("created_by")
    outgoing = (
        SecretMission.objects.filter(clubroom=clubroom, created_by=request.user)
        .exclude(status="declined")
        .select_related("assigned_to")
    )
    form = SecretMissionForm()
    if request.method == "POST":
        form = SecretMissionForm(request.POST)
        if form.is_valid():
            create_mission(clubroom=clubroom, creator=request.user, text=form.cleaned_data["text"])
            messages.success(request, "Geheimer Auftrag angelegt.")
            return redirect("playbook:missions")
    return render(
        request,
        "playbook/missions.html",
        {"form": form, "incoming": incoming, "outgoing": outgoing, "clubroom": clubroom},
    )


@login_required
@require_POST
def mission_respond(request, pk):
    membership = _membership_or_denied(request)
    mission = get_object_or_404(SecretMission, pk=pk, clubroom=membership.clubroom)
    try:
        respond_mission(
            mission=mission, user=request.user, accept=request.POST.get("action") == "accept"
        )
    except ValidationError as exc:
        for message in exc.messages:
            messages.error(request, message)
    else:
        messages.success(request, "Auftrag beantwortet.")
    return redirect("playbook:missions")


@login_required
@require_POST
def mission_complete(request, pk):
    membership = _membership_or_denied(request)
    mission = get_object_or_404(SecretMission, pk=pk, clubroom=membership.clubroom)
    try:
        complete_mission(mission=mission, user=request.user)
    except ValidationError as exc:
        for message in exc.messages:
            messages.error(request, message)
    else:
        messages.success(request, "Auftrag erledigt.")
    return redirect("playbook:missions")
