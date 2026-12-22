from datetime import timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import Http404, JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.calendar.services import countdown_for
from apps.calendar.surprises import ensure_events_for_clubroom
from apps.capsules.services import sealed_for
from apps.clubroom.models import Membership
from apps.clubroom.permissions import OWNER
from apps.core.live import fingerprint, is_htmx, live_response
from apps.feed.delivery import notification_text, send_via_channel
from apps.feed.models import (
    PROVIDER_GOTIFY,
    NotificationChannel,
    NotificationSubscription,
)
from apps.gratitude.services import random_partner_gratitude
from apps.lounge.forms import CheckInForm
from apps.lounge.models import CheckIn
from apps.lounge.services import (
    barometer,
    check_in_today,
    create_check_in,
    has_weekly_review,
    next_action,
    set_safe_mode,
    toggle_weekly_review,
    weekly_review,
)
from apps.lounge.summaries import (
    latest_visible_insight,
    latest_visible_talk_note,
    museum_memories,
    next_date_night,
)
from apps.preferences.services import spotlight_answer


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
    if membership is None or not membership.has_module_access("lounge"):
        raise PermissionDenied("Kein Zugriff auf die Lounge.")
    return membership


def _course(mood_data):
    course = mood_data["overall"].get("mood")
    if course is None:
        return "Noch keine Daten", "text-stone-400"
    if course < 2:
        return "belastet", "text-rose-300"
    if course < 3:
        return "gemischt", "text-amber-300"
    if course < 4:
        return "stabil", "text-emerald-300"
    return "gut", "text-emerald-300"


@login_required
def index(request):
    membership = _membership_or_denied(request)
    clubroom = membership.clubroom
    if membership.role == OWNER and membership.has_module_access("calendar"):
        ensure_events_for_clubroom(clubroom)
    today_check_in = check_in_today(clubroom, request.user)
    can_write = membership.can_write_module("lounge")
    review_opt_in = has_weekly_review(clubroom, request.user)
    review = weekly_review(clubroom, request.user) if review_opt_in else None
    mood_data = barometer(clubroom)
    course_label, course_class = _course(mood_data)
    barometer_version = fingerprint(CheckIn.objects.filter(clubroom=clubroom))
    preference_spotlight = None
    gratitude_spotlight = None
    insight_summary = None
    talk_summary = None
    date_summary = None
    museum_images = None
    if membership.role == OWNER:
        preference_spotlight = spotlight_answer(
            clubroom=clubroom,
            user=request.user,
            session=request.session,
            refresh=request.GET.get("vorliebe") == "neu",
        )
        if membership.has_module_access("gratitude"):
            gratitude_spotlight = random_partner_gratitude(
                clubroom=clubroom,
                user=request.user,
            )
        if membership.has_module_access("insights"):
            insight_summary = latest_visible_insight(clubroom=clubroom, user=request.user)
        if membership.has_module_access("deep_talk"):
            talk_summary = latest_visible_talk_note(clubroom=clubroom, user=request.user)
        if membership.has_module_access("calendar"):
            date_summary = next_date_night(clubroom=clubroom)
        if membership.has_module_access("gallery"):
            museum_images = museum_memories(clubroom=clubroom, user=request.user)
    next_action_key = f"lounge_next_action_dismissed_{timezone.localdate()}"
    if request.GET.get("dismiss_action") == "1":
        request.session[next_action_key] = True
        request.session.modified = True
    conductor = (
        None
        if request.session.get(next_action_key)
        else next_action(clubroom=clubroom, user=request.user)
    )
    next_capsule = None
    capsule_countdown = None
    onboarding_needed = False
    onboarding_any_open = False
    onboarding_own_checks = []
    onboarding_own_done = 0
    onboarding_own_total = 0
    onboarding_own_next_url = ""
    onboarding_own_next_label = ""
    onboarding_partner_checks = []
    onboarding_partner_done = 0
    onboarding_partner_total = 0
    onboarding_partner_user = None
    if membership.role == OWNER:
        next_capsule = sealed_for(clubroom=clubroom, user=request.user).first()
        if next_capsule is not None:
            capsule_countdown = countdown_for(next_capsule.unlock_at)
        from apps.profiles.services import (
            active_owner_memberships,
            get_progress,
            maybe_complete_onboarding,
            onboarding_checklist,
        )

        owner_memberships = list(active_owner_memberships(clubroom))
        for owner_membership in owner_memberships:
            maybe_complete_onboarding(clubroom=clubroom, user=owner_membership.user)
        profile_progress = get_progress(clubroom, request.user)
        onboarding_own_checks = onboarding_checklist(
            clubroom=clubroom, user=request.user, progress=profile_progress
        )
        onboarding_own_done = sum(1 for item in onboarding_own_checks if item["done"])
        onboarding_own_total = len(onboarding_own_checks)
        own_incomplete = (
            profile_progress is None
            or profile_progress.completed_at is None
            or onboarding_own_done < onboarding_own_total
        )
        onboarding_needed = own_incomplete
        first_open = next((item for item in onboarding_own_checks if not item["done"]), None)
        if own_incomplete:
            if first_open is not None:
                onboarding_own_next_url = (
                    f"{reverse('profiles:onboarding')}?schritt={first_open['key']}"
                )
                onboarding_own_next_label = f"Weiter: {first_open['label']}"
            else:
                onboarding_own_next_url = reverse("profiles:onboarding")
                onboarding_own_next_label = "Startpunkt öffnen"
        partner = next(
            (
                owner_membership
                for owner_membership in owner_memberships
                if owner_membership.user_id != request.user.pk
            ),
            None,
        )
        partner_incomplete = False
        if partner is not None:
            onboarding_partner_user = partner.user
            partner_progress = get_progress(clubroom, partner.user)
            onboarding_partner_checks = onboarding_checklist(
                clubroom=clubroom, user=partner.user, progress=partner_progress
            )
            onboarding_partner_done = sum(1 for item in onboarding_partner_checks if item["done"])
            onboarding_partner_total = len(onboarding_partner_checks)
            partner_incomplete = (
                partner_progress is None
                or partner_progress.completed_at is None
                or onboarding_partner_done < onboarding_partner_total
            )
        onboarding_any_open = own_incomplete or partner_incomplete
    return render(
        request,
        "lounge/index.html",
        {
            "clubroom": clubroom,
            "membership": membership,
            "form": CheckInForm() if can_write and today_check_in is None else None,
            "today_check_in": today_check_in,
            "can_write": can_write,
            "barometer": mood_data,
            "course_label": course_label,
            "course_class": course_class,
            "barometer_version": barometer_version,
            "review_opt_in": review_opt_in,
            "review": review,
            "has_feed": membership.has_module_access("feed"),
            "preference_spotlight": preference_spotlight,
            "gratitude_spotlight": gratitude_spotlight,
            "insight_summary": insight_summary,
            "talk_summary": talk_summary,
            "date_summary": date_summary,
            "museum_images": museum_images,
            "has_summaries": any(
                (insight_summary, talk_summary, date_summary, gratitude_spotlight)
            ),
            "conductor": conductor,
            "next_capsule": next_capsule,
            "capsule_countdown": capsule_countdown,
            "onboarding_needed": onboarding_needed,
            "onboarding_any_open": onboarding_any_open,
            "onboarding_own_checks": onboarding_own_checks,
            "onboarding_own_done": onboarding_own_done,
            "onboarding_own_total": onboarding_own_total,
            "onboarding_own_next_url": onboarding_own_next_url,
            "onboarding_own_next_label": onboarding_own_next_label,
            "onboarding_partner_checks": onboarding_partner_checks,
            "onboarding_partner_done": onboarding_partner_done,
            "onboarding_partner_total": onboarding_partner_total,
            "onboarding_partner_user": onboarding_partner_user,
        },
    )


@login_required
def barometer_live(request):
    membership = _membership_or_denied(request)
    clubroom = membership.clubroom
    mood_data = barometer(clubroom)
    course_label, course_class = _course(mood_data)
    version = fingerprint(
        CheckIn.objects.filter(clubroom=clubroom),
        extra=f"user:{request.user.pk}",
    )
    return live_response(
        request,
        template="lounge/_barometer_live.html",
        context={
            "barometer": mood_data,
            "course_label": course_label,
            "course_class": course_class,
        },
        version=version,
    )


@login_required
def mood_dashboard(request):
    membership = (
        Membership.objects.filter(
            user=request.user,
            revoked_at__isnull=True,
            clubroom__deleted_at__isnull=True,
        )
        .select_related("clubroom")
        .first()
    )
    if membership is None or not membership.has_module_access("lounge"):
        raise Http404
    clubroom = membership.clubroom
    days = 30
    try:
        days = int(request.GET.get("tage", "30"))
    except ValueError:
        pass
    if days not in {7, 30, 90}:
        days = 30
    start = timezone.localdate() - timedelta(days=days - 1)
    end = timezone.localdate()
    check_ins = list(
        CheckIn.objects.filter(clubroom=clubroom, date__gte=start)
        .select_related("user")
        .order_by("date", "user_id")
    )
    dates = [start + timedelta(days=index) for index in range(days)]
    metrics = [
        ("mood", "Stimmung", "Wie war der Tag emotional?"),
        ("energy", "Energie", "Wie viel Kraft war da?"),
        ("closeness", "Nähe", "Wie nah habt ihr euch gefühlt?"),
    ]
    palette = ["#f5b942", "#8bd8bd", "#f08a7a", "#93c5fd"]
    people = [
        {
            "user_id": owner.user_id,
            "name": owner.user.display_label,
            "color": palette[index % len(palette)],
            "values": {key: {} for key, _, _ in metrics},
        }
        for index, owner in enumerate(
            clubroom.active_memberships()
            .filter(role=OWNER)
            .select_related("user")
            .order_by("user__username")
        )
    ]
    people_by_id = {person["user_id"]: person for person in people}
    for check_in in check_ins:
        person = people_by_id.get(check_in.user_id)
        if person is None:
            continue
        for key, _, _ in metrics:
            person["values"][key][check_in.date] = getattr(check_in, key)

    width, height, left, right, top, bottom = 800, 240, 42, 18, 18, 30
    chart_width = width - left - right
    chart_height = height - top - bottom
    ticks = []
    for value in range(1, 6):
        y = top + chart_height - ((value - 1) / 4) * chart_height
        ticks.append(
            {
                "value": value,
                "y": f"{y:.1f}",
                "label_y": f"{y + 4:.1f}",
                "label_x": left - 8,
            }
        )
    x_ticks = [
        {
            "x": f"{left + (index / max(1, days - 1)) * chart_width:.1f}",
            "label": dates[index].strftime("%d.%m."),
            "anchor": "start" if index == 0 else "end" if index == days - 1 else "middle",
        }
        for index in {0, days // 2, days - 1}
    ]

    def points(values):
        rendered = []
        plotted = []
        for index, day in enumerate(dates):
            value = values.get(day)
            if value is None:
                continue
            x = left + (index / max(1, days - 1)) * chart_width
            y = top + chart_height - ((value - 1) / 4) * chart_height
            rendered.append(f"{x:.1f},{y:.1f}")
            plotted.append({"x": f"{x:.1f}", "y": f"{y:.1f}", "value": value})
        return " ".join(rendered), plotted

    panels = []
    for key, label, description in metrics:
        series = []
        for person in people:
            values = person["values"][key]
            rendered_points, plotted = points(values)
            series.append(
                {
                    "name": person["name"],
                    "color": person["color"],
                    "points": rendered_points,
                    "plotted": plotted,
                    "has_data": bool(values),
                }
            )
        all_values = [value for person in people for value in person["values"][key].values()]
        panels.append(
            {
                "key": key,
                "label": label,
                "description": description,
                "series": series,
                "average": (sum(all_values) / len(all_values)) if all_values else None,
                "has_data": bool(all_values),
            }
        )

    for person in people:
        person["latest"] = {}
        person["averages"] = {}
        for key, _, _ in metrics:
            values = person["values"][key]
            values_in_order = [values[day] for day in dates if day in values]
            person["latest"][key] = values_in_order[-1] if values_in_order else None
            person["averages"][key] = (
                (sum(values_in_order) / len(values_in_order)) if values_in_order else None
            )
        person["metric_stats"] = [
            {
                "key": key,
                "label": label,
                "latest": person["latest"][key],
                "average": person["averages"][key],
            }
            for key, label, _ in metrics
        ]

    return render(
        request,
        "lounge/mood.html",
        {
            "clubroom": clubroom,
            "days": days,
            "start": start,
            "end": end,
            "people": people,
            "panels": panels,
            "width": width,
            "height": height,
            "left": left,
            "top": top,
            "chart_width": chart_width,
            "chart_height": chart_height,
            "ticks": ticks,
            "x_ticks": x_ticks,
            "x_label_y": height - 8,
            "has_data": bool(check_ins),
        },
    )


@login_required
@require_POST
def check_in(request):
    membership = _membership_or_denied(request)
    form = CheckInForm(request.POST)
    htmx = is_htmx(request)
    if not form.is_valid():
        messages.error(request, "Bitte alle Werte zwischen 1 und 5 wählen.")
        if htmx:
            return render(
                request,
                "lounge/_checkin_response.html",
                {"today_check_in": None, "form": form, "can_write": True},
            )
        return redirect("lounge:index")
    try:
        create_check_in(
            clubroom=membership.clubroom,
            user=request.user,
            mood=form.cleaned_data["mood"],
            energy=form.cleaned_data["energy"],
            closeness=form.cleaned_data["closeness"],
        )
    except ValidationError as exc:
        for message in exc.messages:
            messages.error(request, message)
        if htmx:
            return render(
                request,
                "lounge/_checkin_response.html",
                {
                    "today_check_in": check_in_today(membership.clubroom, request.user),
                    "form": form,
                    "can_write": True,
                },
            )
    else:
        if membership.role == "owner":
            from apps.profiles.services import maybe_complete_onboarding

            maybe_complete_onboarding(clubroom=membership.clubroom, user=request.user)
        messages.success(request, "Check-in gespeichert.")
        if htmx:
            return render(
                request,
                "lounge/_checkin_response.html",
                {
                    "today_check_in": check_in_today(membership.clubroom, request.user),
                    "form": None,
                    "can_write": True,
                },
            )
    return redirect("lounge:index")


@login_required
@require_POST
def toggle_review(request):
    membership = _membership_or_denied(request)
    try:
        enabled = toggle_weekly_review(clubroom=membership.clubroom, user=request.user)
    except ValidationError as exc:
        for message in exc.messages:
            messages.error(request, message)
    else:
        if enabled:
            messages.success(request, "Wochenrückblick aktiviert.")
        else:
            messages.success(request, "Wochenrückblick deaktiviert.")
    return redirect("lounge:index")


@login_required
@require_POST
def notification_subscription(request):
    membership = _membership_or_denied(request)
    channel = NotificationChannel.objects.filter(
        pk=request.POST.get("channel_id"),
        clubroom=membership.clubroom,
        is_enabled=True,
        delivery_mode="personal",
    ).first()
    if channel is None:
        messages.error(request, "Dieser Kanal ist nicht verfügbar.")
        return redirect("accounts:profile")

    action = request.POST.get("action")
    destination = request.POST.get("destination", "").strip()
    if len(destination) > 255:
        messages.error(request, "Ziel ist zu lang.")
        return redirect("accounts:profile")

    subscription, _ = NotificationSubscription.objects.get_or_create(
        channel=channel, user=request.user
    )
    if action == "test":
        target = destination or (channel.get_config().get("default_target") or "").strip()
        if not target and channel.provider != PROVIDER_GOTIFY:
            messages.error(request, "Bitte zuerst ein Ziel für den Test eintragen.")
        elif send_via_channel(channel, target, notification_text()):
            messages.success(request, "Testnachricht gesendet.")
        else:
            messages.error(request, "Testnachricht fehlgeschlagen. Logs prüfen.")
        return redirect("accounts:profile")
    if action == "disable":
        subscription.is_enabled = False
        subscription.save(update_fields=["is_enabled", "updated_at"])
        messages.success(request, "Push-Benachrichtigung deaktiviert.")
        return redirect("accounts:profile")

    config = channel.get_config()
    if not destination and not config.get("default_target") and channel.provider != PROVIDER_GOTIFY:
        messages.error(
            request,
            "Für diesen Kanal wird ein Ziel benötigt (Telefonnummer, Chat-ID oder Raum-ID).",
        )
        return redirect("accounts:profile")

    if destination:
        subscription.destination = destination
    subscription.is_enabled = True
    subscription.save(update_fields=["destination", "is_enabled", "updated_at"])
    messages.success(request, "Push-Benachrichtigung aktiviert. Nur ein Link, kein Inhalt.")
    return redirect("accounts:profile")


@login_required
@require_POST
def safe_mode_sync(request):
    _membership_or_denied(request)
    active = request.POST.get("active") == "1"
    delivered = set_safe_mode(user=request.user, active=active)
    return JsonResponse(
        {
            "active": request.user.is_safe_mode_active,
            "delivered": delivered,
        }
    )


@login_required
@require_POST
def safe_mode(request):
    _membership_or_denied(request)
    active = request.POST.get("active") == "1"
    delivered = set_safe_mode(user=request.user, active=active)
    if active:
        messages.success(request, "Safe Mode aktiviert. Benachrichtigungen werden gepuffert.")
    else:
        messages.success(
            request,
            f"Safe Mode deaktiviert. {delivered} gepufferte Benachrichtigungen "
            "wurden ohne Inhalt zugestellt.",
        )
    return redirect("accounts:profile")
