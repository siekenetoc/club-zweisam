from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.capsules.forms import TimeCapsuleForm
from apps.capsules.models import TimeCapsule
from apps.capsules.services import (
    capsule_condition_opted_in,
    create_capsule,
    delete_capsule,
    notify_due_capsules,
    open_capsule,
    openable_for,
    opened_for,
    revoke_capsule,
    sealed_for,
    toggle_capsule_condition_opt_in,
    waiting_conditions_for,
)
from apps.clubroom.models import Membership
from apps.clubroom.permissions import OWNER


def _membership(request):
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
        or membership.role != OWNER
        or not membership.has_module_access("capsules")
    ):
        raise PermissionDenied("Kein Zugriff auf Zeitkapseln.")
    return membership


def _recipient(membership, user):
    return (
        membership.clubroom.active_memberships()
        .filter(role=OWNER)
        .exclude(user=user)
        .select_related("user")
        .first()
    )


def index(request):
    membership = _membership(request)
    clubroom = membership.clubroom
    notify_due_capsules(clubroom=clubroom)
    return render(
        request,
        "capsules/index.html",
        {
            "clubroom": clubroom,
            "sealed": sealed_for(clubroom=clubroom, user=request.user),
            "openable": openable_for(clubroom=clubroom, user=request.user),
            "opened": opened_for(clubroom=clubroom, user=request.user),
            "waiting": waiting_conditions_for(clubroom=clubroom, user=request.user),
            "sent": TimeCapsule.objects.filter(
                clubroom=clubroom, author=request.user, revoked_at__isnull=True
            ).select_related("recipient"),
            "condition_opted_in": capsule_condition_opted_in(clubroom=clubroom, user=request.user),
        },
    )


@login_required
def create(request):
    membership = _membership(request)
    partner = _recipient(membership, request.user)
    if partner is None:
        raise PermissionDenied("Für eine Kapsel braucht ihr eine zweite Hauptperson.")
    if request.method == "POST":
        form = TimeCapsuleForm(request.POST)
        if form.is_valid():
            try:
                create_capsule(
                    clubroom=membership.clubroom,
                    author=request.user,
                    recipient=partner.user,
                    kind=form.cleaned_data["kind"],
                    content=form.cleaned_data["content"],
                    unlock_at=form.cleaned_data["unlock_at"],
                    reason=form.cleaned_data["reason"],
                    unlock_mode=form.cleaned_data["unlock_mode"],
                    condition_type=form.cleaned_data["condition_type"],
                    condition_threshold=form.cleaned_data["condition_threshold"],
                )
            except ValidationError as exc:
                for message in exc.messages:
                    messages.error(request, message)
            else:
                messages.success(request, "Zeitkapsel versiegelt.")
                return redirect("capsules:index")
    else:
        form = TimeCapsuleForm()
    return render(
        request,
        "capsules/create.html",
        {"form": form, "clubroom": membership.clubroom, "recipient": partner.user},
    )


@login_required
@require_POST
def open_capsule_view(request, pk):
    membership = _membership(request)
    capsule = get_object_or_404(TimeCapsule, pk=pk, clubroom=membership.clubroom)
    try:
        open_capsule(
            capsule=capsule,
            user=request.user,
            override=request.POST.get("override") == "1",
        )
    except ValidationError as exc:
        for message in exc.messages:
            messages.error(request, message)
    return redirect("capsules:index")


@login_required
@require_POST
def revoke(request, pk):
    membership = _membership(request)
    capsule = get_object_or_404(TimeCapsule, pk=pk, clubroom=membership.clubroom)
    try:
        revoke_capsule(capsule=capsule, user=request.user)
    except ValidationError as exc:
        for message in exc.messages:
            messages.error(request, message)
    return redirect("capsules:index")


@login_required
@require_POST
def delete(request, pk):
    membership = _membership(request)
    capsule = get_object_or_404(TimeCapsule, pk=pk, clubroom=membership.clubroom)
    try:
        delete_capsule(capsule=capsule, user=request.user)
    except ValidationError as exc:
        for message in exc.messages:
            messages.error(request, message)
    return redirect("capsules:index")


@login_required
@require_POST
def condition_opt_in(request):
    membership = _membership(request)
    enabled = request.POST.get("enabled") == "1"
    toggle_capsule_condition_opt_in(
        clubroom=membership.clubroom, user=request.user, enabled=enabled
    )
    messages.success(request, "Bedingungs-Hinweise aktualisiert.")
    return redirect("capsules:index")
