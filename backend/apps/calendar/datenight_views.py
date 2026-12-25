from datetime import timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.calendar.datenight_forms import DateNightForm
from apps.calendar.models import (
    CATEGORY_DATE,
    STATUS_ACCEPTED,
    STATUS_CANCELLED,
    STATUS_DECLINED,
    STATUS_PROPOSED,
    CalendarEntry,
    DateNight,
)
from apps.calendar.services import countdown_for, next_pitch
from apps.clubroom.models import Membership
from apps.clubroom.permissions import OWNER
from apps.feed.models import (
    EVENT_DATE_NIGHT_ACCEPTED,
    EVENT_DATE_NIGHT_CANCELLED,
    EVENT_DATE_NIGHT_DECLINED,
    EVENT_DATE_NIGHT_PROPOSED,
    EVENT_PITCH_ACCEPTED,
    EVENT_PITCH_CANCELLED,
    EVENT_PITCH_DECLINED,
    EVENT_PITCH_PROPOSED,
)
from apps.feed.services import record_event

PITCH_ACTIONS = {
    "proposed": (EVENT_DATE_NIGHT_PROPOSED, EVENT_PITCH_PROPOSED, "vorgeschlagen."),
    "accepted": (EVENT_DATE_NIGHT_ACCEPTED, EVENT_PITCH_ACCEPTED, "bestätigt."),
    "declined": (EVENT_DATE_NIGHT_DECLINED, EVENT_PITCH_DECLINED, "abgelehnt."),
    "cancelled": (EVENT_DATE_NIGHT_CANCELLED, EVENT_PITCH_CANCELLED, "abgesagt."),
}


def _owner(request):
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
        or not membership.has_module_access("calendar")
    ):
        raise PermissionDenied("Kein Zugriff auf DateNight.")
    return membership


def _is_date_night(night) -> bool:
    return night.category == CATEGORY_DATE


def _pitch_notice(night, action: str) -> str:
    label = "DateNight" if _is_date_night(night) else night.get_category_display()
    return f"{label} {PITCH_ACTIONS[action][2]}"


def _announce(request, night, action: str) -> str:
    date_event, pitch_event, _verb = PITCH_ACTIONS[action]
    is_date_night = _is_date_night(night)
    partner_ids = list(
        night.clubroom.memberships.filter(revoked_at__isnull=True, role=OWNER)
        .exclude(user=request.user)
        .values_list("user_id", flat=True)
    )
    notice = _pitch_notice(night, action)
    record_event(
        clubroom=night.clubroom,
        event_type=date_event if is_date_night else pitch_event,
        actor=request.user,
        target_type="calendar.datenight" if is_date_night else "calendar.pitch",
        target_id=night.pk,
        notify_user_ids=partner_ids,
        link_path=(reverse("datenight:index") if is_date_night else reverse("calendar:index")),
        chat_notice=notice,
        chat_link_label="Zur DateNight" if is_date_night else "Zum Pitch",
    )
    return notice


def index(request):
    membership = _owner(request)
    clubroom = membership.clubroom
    open_night = (
        DateNight.objects.filter(clubroom=clubroom, status=STATUS_PROPOSED)
        .select_related("proposed_by")
        .first()
    )
    accepted = DateNight.objects.filter(
        clubroom=clubroom, status=STATUS_ACCEPTED, scheduled_for__gte=timezone.now()
    ).select_related("proposed_by")[:5]
    history = DateNight.objects.filter(clubroom=clubroom).exclude(status=STATUS_PROPOSED)[:10]
    form = DateNightForm()
    pitch = next_pitch(clubroom)
    pitch_countdown = countdown_for(pitch.start_at) if pitch else None
    if request.method == "POST":
        form = DateNightForm(request.POST)
        if form.is_valid():
            night = form.save(commit=False)
            night.clubroom = clubroom
            night.proposed_by = request.user
            night.save()
            messages.success(request, _announce(request, night, "proposed"))
            return redirect("datenight:index")
    return render(
        request,
        "datenight/index.html",
        {
            "clubroom": clubroom,
            "form": form,
            "open_night": open_night,
            "accepted": accepted,
            "history": history,
            "pitch": pitch,
            "pitch_countdown": pitch_countdown,
        },
    )


@login_required
@require_POST
def respond(request, pk):
    membership = _owner(request)
    night = get_object_or_404(DateNight, pk=pk, clubroom=membership.clubroom)
    action = request.POST.get("action")
    if night.status != STATUS_PROPOSED:
        messages.error(request, "Diese DateNight ist nicht mehr offen.")
        return redirect("datenight:index")
    if night.proposed_by_id == request.user.id:
        messages.error(request, "Die Antwort muss von der anderen Person kommen.")
        return redirect("datenight:index")
    if action == "accept":
        night.status = STATUS_ACCEPTED
        night.responded_by = request.user
        night.responded_at = timezone.now()
        night.save(update_fields=["status", "responded_by", "responded_at", "updated_at"])
        entry_title = (
            f"DateNight: {night.motto}"
            if _is_date_night(night)
            else f"{night.get_category_display()}: {night.motto}"
        )
        entry = CalendarEntry.objects.create(
            clubroom=membership.clubroom,
            created_by=request.user,
            kind="event",
            category=night.category,
            title=entry_title,
            description=night.note,
            start_at=night.scheduled_for,
            end_at=night.scheduled_for + timedelta(hours=2),
        )
        night.calendar_entry = entry
        night.save(update_fields=["calendar_entry", "updated_at"])
        messages.success(request, _announce(request, night, "accepted"))
    elif action == "decline":
        if night.calendar_entry_id:
            night.calendar_entry.delete()
            night.calendar_entry = None
        night.status = STATUS_DECLINED
        night.responded_by = request.user
        night.responded_at = timezone.now()
        night.save(
            update_fields=["status", "responded_by", "responded_at", "calendar_entry", "updated_at"]
        )
        messages.success(request, _announce(request, night, "declined"))
    return redirect("datenight:index")


@login_required
@require_POST
def cancel(request, pk):
    membership = _owner(request)
    night = get_object_or_404(DateNight, pk=pk, clubroom=membership.clubroom)
    if night.status not in {STATUS_PROPOSED, STATUS_ACCEPTED}:
        messages.error(request, "Diese DateNight kann nicht abgesagt werden.")
    else:
        if night.calendar_entry_id:
            night.calendar_entry.delete()
            night.calendar_entry = None
        night.status = STATUS_CANCELLED
        night.responded_by = request.user
        night.responded_at = timezone.now()
        night.save(
            update_fields=["status", "responded_by", "responded_at", "calendar_entry", "updated_at"]
        )
        messages.success(request, _announce(request, night, "cancelled"))
    return redirect("datenight:index")
