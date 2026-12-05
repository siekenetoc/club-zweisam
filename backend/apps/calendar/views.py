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
from apps.calendar.models import CATEGORY_CHOICES, CalendarEntry, CalendarFeedToken
from apps.calendar.services import countdown_for, next_pitch
from apps.clubroom.models import Membership
from apps.clubroom.permissions import OWNER
from apps.core.live import is_htmx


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


@login_required
def advent_calendars(request):
    membership = _owner(request)
    from apps.calendar.forms import AdventCalendarForm
    from apps.calendar.models import AdventCalendar
    from apps.calendar.services import create_advent_calendar

    form = AdventCalendarForm()
    if request.method == "POST":
        form = AdventCalendarForm(request.POST)
        if form.is_valid():
            try:
                create_advent_calendar(
                    clubroom=membership.clubroom,
                    user=request.user,
                    title=form.cleaned_data["title"],
                    start_date=form.cleaned_data["start_date"],
                    length=int(form.cleaned_data["length"]),
                )
            except ValueError as exc:
                messages.error(request, str(exc))
            else:
                messages.success(request, "Adventskalender angelegt.")
                return redirect("calendar:advent")
    return render(
        request,
        "calendar/advent.html",
        {
            "clubroom": membership.clubroom,
            "form": form,
            "calendars": AdventCalendar.objects.filter(
                clubroom=membership.clubroom
            ).prefetch_related("doors"),
            "today": timezone.localdate(),
        },
    )


@login_required
@require_POST
def open_advent_door(request, pk):
    membership = _owner(request)
    from apps.calendar.models import AdventDoor

    door = get_object_or_404(AdventDoor, pk=pk, calendar__clubroom=membership.clubroom)
    error = ""
    if not door.is_available():
        error = "Dieses Türchen öffnet sich erst an seinem Tag."
    elif door.opened_at is None:
        door.opened_at = timezone.now()
        door.opened_by = request.user
        door.save(update_fields=["opened_at", "opened_by", "updated_at"])
    if is_htmx(request):
        return render(
            request,
            "calendar/_advent_door.html",
            {"door": door, "error": error},
        )
    if error:
        messages.error(request, error)
    else:
        messages.success(request, "Türchen geöffnet.")
    return redirect("calendar:advent")
