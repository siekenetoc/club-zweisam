import calendar as pycalendar
from datetime import date, datetime, time, timedelta

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.formats import date_format
from django.views.decorators.http import require_POST

from apps.calendar.forms import CalendarEntryForm
from apps.calendar.ics import build_ics
from apps.calendar.models import (
    CATEGORY_CHOICES,
    STATUS_ACTIVE,
    STATUS_PROPOSED,
    CalendarEntry,
    CalendarFeedToken,
    DateNight,
    SurpriseDoor,
    SurpriseEvent,
    SurprisePause,
)
from apps.calendar.services import countdown_for, next_pitch
from apps.calendar.surprises import (
    ensure_events_for_clubroom,
    history_events_for_clubroom,
    lounge_announcement_context,
    open_door,
    skip_door,
    surprise_state,
)
from apps.calendar.surprises import toggle_surprise_pause as toggle_surprise_pause_service
from apps.clubroom.models import Membership
from apps.clubroom.permissions import OWNER
from apps.core.live import fingerprint, is_htmx, live_response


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
    if membership is None or not membership.has_module_access("calendar"):
        raise PermissionDenied("Kein Zugriff auf den Kalender.")
    if membership.role != OWNER:
        raise PermissionDenied("Nur Hauptmitglieder verwalten den Kalender.")
    return membership


@login_required
def index(request):
    membership = _owner(request)
    clubroom = membership.clubroom
    today = timezone.localdate()
    view = request.GET.get("ansicht", "monat")
    if view not in {"tag", "woche", "monat", "agenda"}:
        view = "monat"
    try:
        selected_date = date.fromisoformat(request.GET.get("datum", ""))
    except ValueError:
        selected_date = today
    try:
        year = int(request.GET.get("jahr", selected_date.year))
        month = int(request.GET.get("monat", selected_date.month))
        if not 1 <= month <= 12:
            raise ValueError
    except ValueError:
        year, month = selected_date.year, selected_date.month

    month_start = date(year, month, 1)
    last_day = pycalendar.monthrange(year, month)[1]
    if view == "monat":
        selected_date = date(year, month, min(selected_date.day, last_day))

    if view == "tag":
        start = datetime.combine(selected_date, time.min, tzinfo=timezone.get_current_timezone())
        end = start + timedelta(days=1)
        entries = CalendarEntry.objects.filter(
            clubroom=clubroom, start_at__gte=start, start_at__lt=end
        )
        month = selected_date.month
        year = selected_date.year
    elif view == "woche":
        start_date = selected_date - timedelta(days=selected_date.weekday())
        end_date = start_date + timedelta(days=7)
        start = datetime.combine(start_date, time.min, tzinfo=timezone.get_current_timezone())
        end = datetime.combine(end_date, time.min, tzinfo=timezone.get_current_timezone())
        entries = CalendarEntry.objects.filter(
            clubroom=clubroom, start_at__gte=start, start_at__lt=end
        )
        month = selected_date.month
        year = selected_date.year
    elif view == "agenda":
        entries = CalendarEntry.objects.filter(
            clubroom=clubroom, start_at__gte=timezone.now()
        ).order_by("start_at")[:100]
    else:
        first = datetime.combine(month_start, time.min, tzinfo=timezone.get_current_timezone())
        last = datetime.combine(
            date(year, month, last_day), time(23, 59, 59), tzinfo=timezone.get_current_timezone()
        )
        entries = CalendarEntry.objects.filter(
            clubroom=clubroom, start_at__gte=first, start_at__lte=last
        )
    category = request.GET.get("kategorie", "")
    if category in {value for value, _ in CATEGORY_CHOICES}:
        entries = entries.filter(category=category)
    entries = entries.select_related("created_by")
    pitch = next_pitch(clubroom)
    pitch_countdown = countdown_for(pitch.start_at) if pitch else None
    open_pitch = (
        DateNight.objects.filter(clubroom=clubroom, status=STATUS_PROPOSED)
        .select_related("proposed_by")
        .first()
    )

    initial = {}
    if request.GET.get("datum"):
        initial["start_at"] = datetime.combine(
            selected_date, time(19, 0), tzinfo=timezone.get_current_timezone()
        )
    form = (
        CalendarEntryForm(initial=initial)
        if view in {"tag", "woche", "monat"}
        else CalendarEntryForm()
    )
    if request.method == "POST":
        form = CalendarEntryForm(request.POST)
        if form.is_valid():
            entry = form.save(commit=False)
            entry.clubroom = clubroom
            entry.created_by = request.user
            entry.save()
            messages.success(request, "Kalendereintrag gespeichert.")
            return redirect("calendar:index")

    entries_list = list(entries)
    entries_by_day = {}
    for entry in entries_list:
        entries_by_day.setdefault(timezone.localtime(entry.start_at).date(), []).append(entry)
    calendar_weeks = []
    if view == "monat":
        for week in pycalendar.Calendar(firstweekday=0).monthdayscalendar(year, month):
            week_days = []
            for day_number in week:
                if day_number == 0:
                    week_days.append(
                        {"day": "", "in_month": False, "today": False, "entries": [], "date": None}
                    )
                    continue
                current = date(year, month, day_number)
                week_days.append(
                    {
                        "day": day_number,
                        "in_month": True,
                        "today": current == today,
                        "entries": entries_by_day.get(current, []),
                        "date": current,
                    }
                )
            calendar_weeks.append(week_days)
    week_start = selected_date - timedelta(days=selected_date.weekday())
    week_days = []
    for index in range(7):
        current = week_start + timedelta(days=index)
        week_days.append(
            {"date": current, "today": current == today, "entries": entries_by_day.get(current, [])}
        )
    if view == "tag":
        prev_date, next_date = selected_date - timedelta(days=1), selected_date + timedelta(days=1)
    elif view == "woche":
        prev_date, next_date = week_start - timedelta(days=7), week_start + timedelta(days=7)
    elif view == "monat":
        prev_date = date(year - 1 if month == 1 else year, 12 if month == 1 else month - 1, 1)
        next_date = date(year + 1 if month == 12 else year, 1 if month == 12 else month + 1, 1)
    else:
        prev_date, next_date = selected_date, selected_date
    prev_year_date = date(year - 1, month, 1)
    next_year_date = date(year + 1, month, 1)
    month_choices = [(number, date_format(date(2000, number, 1), "F")) for number in range(1, 13)]
    token = CalendarFeedToken.objects.filter(
        clubroom=clubroom, user=request.user, revoked_at__isnull=True
    ).first()
    session_raw = request.session.get("calendar_feed_raw", "")
    if session_raw and (token is None or CalendarFeedToken.hash(session_raw) != token.token_hash):
        request.session.pop("calendar_feed_raw", None)
        session_raw = ""
    feed_raw = ""
    if token is not None:
        feed_raw = token.token_secret or session_raw
        if feed_raw and not token.token_secret:
            token.token_secret = feed_raw
            token.save(update_fields=["token_secret", "updated_at"])
    return render(
        request,
        "calendar/index.html",
        {
            "clubroom": clubroom,
            "membership": membership,
            "entries": entries_list,
            "form": form,
            "year": year,
            "month": month,
            "month_label": date_format(month_start, "F"),
            "month_choices": month_choices,
            "view": view,
            "selected_date": selected_date,
            "today": today,
            "week_days": week_days,
            "calendar_weeks": calendar_weeks,
            "prev_date": prev_date,
            "next_date": next_date,
            "prev_year_date": prev_year_date,
            "next_year_date": next_year_date,
            "feed_token": token,
            "feed_raw": feed_raw,
            "pitch": pitch,
            "pitch_countdown": pitch_countdown,
            "open_pitch": open_pitch,
            "category": category,
            "categories": CATEGORY_CHOICES,
        },
    )


@login_required
@require_POST
def delete_entry(request, pk):
    membership = _owner(request)
    entry = get_object_or_404(CalendarEntry, pk=pk, clubroom=membership.clubroom)
    entry.delete()
    messages.success(request, "Kalendereintrag gelöscht.")
    return redirect("calendar:index")


@login_required
@require_POST
def toggle_task(request, pk):
    membership = _owner(request)
    entry = get_object_or_404(CalendarEntry, pk=pk, clubroom=membership.clubroom)
    if entry.kind == "task":
        entry.is_done = not entry.is_done
        entry.done_at = timezone.now() if entry.is_done else None
        entry.save(update_fields=["is_done", "done_at", "updated_at"])
    return redirect("calendar:index")


@login_required
@require_POST
def regenerate_feed(request):
    membership = _owner(request)
    include_details = request.POST.get("include_details") == "on"
    CalendarFeedToken.issue(
        clubroom=membership.clubroom,
        user=request.user,
        include_details=include_details,
    )
    messages.success(request, "Neuer Kalender-Abo-Link erzeugt.")
    return redirect("calendar:index")


def feed(request, token):
    token_hash = CalendarFeedToken.hash(token)
    feed_token = (
        CalendarFeedToken.objects.select_related("clubroom")
        .filter(token_hash=token_hash, revoked_at__isnull=True)
        .first()
    )
    if feed_token is None:
        raise Http404
    entries = CalendarEntry.objects.filter(clubroom=feed_token.clubroom)
    content = build_ics(
        entries,
        include_details=feed_token.include_details,
        domain=settings.PORTAL_BASE_URL.split("://")[-1],
    )
    response = HttpResponse(content, content_type="text/calendar; charset=utf-8")
    response["Content-Disposition"] = 'inline; filename="club-zweisam.ics"'
    response["Cache-Control"] = "no-store"
    return response


def _surprises_live_context(membership, user, today=None):
    clubroom = membership.clubroom
    today = today or timezone.localdate()
    state = surprise_state(clubroom)
    active_event = (
        SurpriseEvent.objects.filter(clubroom=clubroom, status=STATUS_ACTIVE)
        .prefetch_related("doors")
        .first()
    )
    version = fingerprint(
        SurpriseDoor.objects.filter(
            event__clubroom=clubroom,
            event__status=STATUS_ACTIVE,
        ),
        SurprisePause.objects.filter(clubroom=clubroom),
        extra=(
            f"user:{user.pk}:day:{today.isoformat()}:"
            f"ready:{int(state['ready'])}:"
            f"event:{active_event.pk if active_event is not None else 0}"
        ),
    )
    context = {
        "clubroom": clubroom,
        "active_event": active_event,
        "state": state,
        "paused": state["is_paused"],
        "ready": state["ready"],
        "user_paused": user.id in state["paused_user_ids"],
        "today": today,
        "live_version": version,
    }
    return context, version


@login_required
def surprises(request):
    membership = _owner(request)
    clubroom = membership.clubroom
    today = timezone.localdate()
    ensure_events_for_clubroom(clubroom, today=today)
    live_context, _version = _surprises_live_context(membership, request.user, today=today)
    history = history_events_for_clubroom(clubroom, today=today)
    return render(
        request,
        "calendar/surprises.html",
        {
            **live_context,
            "history": history,
        },
    )


@login_required
def surprises_live(request):
    membership = _owner(request)
    today = timezone.localdate()
    ensure_events_for_clubroom(membership.clubroom, today=today)
    context, version = _surprises_live_context(membership, request.user, today=today)
    return live_response(
        request,
        template="calendar/_surprises_live.html",
        context=context,
        version=version,
    )


@login_required
def surprise_announcement_live(request):
    membership = _owner(request)
    today = timezone.localdate()
    ensure_events_for_clubroom(membership.clubroom, today=today)
    announcement, version = lounge_announcement_context(
        membership.clubroom,
        request.user,
        today=today,
    )
    return live_response(
        request,
        template="lounge/_surprise_announcement_live.html",
        context={"announcement": announcement},
        version=version,
    )


@login_required
@require_POST
def open_surprise_door(request, pk):
    membership = _owner(request)
    door = get_object_or_404(
        SurpriseDoor.objects.select_related("event", "event__clubroom"),
        pk=pk,
        event__clubroom=membership.clubroom,
    )
    was_opened = door.opened_at is not None
    error = open_door(door=door, user=request.user)
    door.refresh_from_db()
    context = {
        "door": door,
        "error": error,
        "just_opened": not error and not was_opened,
        "paused": surprise_state(membership.clubroom)["is_paused"],
        "can_open": not error and door.event.status == STATUS_ACTIVE,
    }
    if is_htmx(request):
        return render(request, "calendar/_surprise_door.html", context)
    if error:
        messages.error(request, error)
    else:
        messages.success(request, "Türchen geöffnet.")
    return redirect("calendar:surprises")


@login_required
@require_POST
def skip_surprise_door(request, pk):
    membership = _owner(request)
    door = get_object_or_404(
        SurpriseDoor.objects.select_related("event", "event__clubroom"),
        pk=pk,
        event__clubroom=membership.clubroom,
    )
    error = skip_door(door=door, user=request.user)
    door.refresh_from_db()
    context = {
        "door": door,
        "error": error,
        "just_opened": False,
        "paused": surprise_state(membership.clubroom)["is_paused"],
        "can_open": not error and door.event.status == STATUS_ACTIVE,
    }
    if is_htmx(request):
        return render(request, "calendar/_surprise_door.html", context)
    if error:
        messages.error(request, error)
    else:
        messages.success(request, "Türchen übersprungen.")
    return redirect("calendar:surprises")


@login_required
@require_POST
def surprise_pause(request):
    membership = _owner(request)
    try:
        paused = toggle_surprise_pause_service(
            clubroom=membership.clubroom,
            user=request.user,
        )
    except ValueError as exc:
        messages.error(request, str(exc))
    else:
        if paused:
            messages.success(request, "Überraschungen pausiert.")
        else:
            messages.success(request, "Überraschungen wieder aktiv.")
    return redirect("calendar:surprises")
