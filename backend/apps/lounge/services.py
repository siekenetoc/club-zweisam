from datetime import timedelta

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Avg, Count
from django.utils import timezone

from apps.clubroom.models import Membership
from apps.clubroom.permissions import OWNER
from apps.feed.models import EVENT_CHECKIN_CREATED
from apps.feed.services import deliver_queued_notifications, record_event
from apps.lounge.models import CheckIn, WeeklyReviewOptIn, today


def _require_lounge_member(clubroom, user, write: bool = False) -> Membership:
    membership = Membership.objects.filter(
        clubroom=clubroom, user=user, revoked_at__isnull=True
    ).first()
    if membership is None or not membership.has_module_access("lounge"):
        raise ValidationError("Kein Zugriff auf die Lounge.")
    if write and not membership.can_write_module("lounge"):
        raise ValidationError("Lesender Zugriff – kein Check-in möglich.")
    return membership


def create_check_in(
    *,
    clubroom,
    user,
    mood: int,
    energy: int,
    closeness: int,
    source: str = "daily",
) -> CheckIn:
    _require_lounge_member(clubroom, user, write=True)
    if any(value not in range(1, 6) for value in (mood, energy, closeness)):
        raise ValidationError("Alle Werte müssen zwischen 1 und 5 liegen.")
    try:
        with transaction.atomic():
            check_in = CheckIn.objects.create(
                clubroom=clubroom,
                user=user,
                date=today(),
                mood=mood,
                energy=energy,
                closeness=closeness,
                source=source,
            )
            if source == "daily":
                record_event(
                    clubroom=clubroom,
                    event_type=EVENT_CHECKIN_CREATED,
                    actor=user,
                    target_type="lounge.checkin",
                    target_id=check_in.pk,
                )
                from apps.capsules.models import CONDITION_CHECKIN_LOW
                from apps.capsules.services import mark_condition_met

                mark_condition_met(
                    clubroom=clubroom,
                    user=user,
                    condition_type=CONDITION_CHECKIN_LOW,
                    value=mood,
                )
            return check_in
    except IntegrityError as exc:
        raise ValidationError("Für heute liegt bereits ein Check-in vor.") from exc


def check_in_when_label(check_in, day=None) -> str:
    if check_in is None:
        return ""
    day = day or today()
    stamp = (
        timezone.localtime(check_in.created_at)
        if timezone.is_aware(check_in.created_at)
        else check_in.created_at
    )
    stamp_day = stamp.date()
    if stamp_day == day:
        return f"Heute, {stamp:%H:%M} Uhr"
    if stamp_day == day - timedelta(days=1):
        return f"Gestern, {stamp:%H:%M} Uhr"
    return f"{stamp:%d.%m.%Y, %H:%M} Uhr"


def barometer(clubroom, days: int = 3):
    day = today()
    start = day - timedelta(days=days - 1)
    check_ins = CheckIn.objects.filter(clubroom=clubroom, date__gte=start)
    overall = check_ins.aggregate(
        mood=Avg("mood"), energy=Avg("energy"), closeness=Avg("closeness")
    )
    per_user_rows = {
        row["user_id"]: row
        for row in check_ins.values("user_id", "user__username")
        .annotate(
            mood=Avg("mood"),
            energy=Avg("energy"),
            closeness=Avg("closeness"),
            count=Count("id"),
        )
        .order_by("user__username")
    }
    latest_by_user = {}
    for check_in in (
        CheckIn.objects.filter(clubroom=clubroom)
        .select_related("user")
        .order_by("-date", "-created_at", "-id")
    ):
        latest_by_user.setdefault(check_in.user_id, check_in)

    users_by_id = {
        membership.user_id: membership.user
        for membership in Membership.objects.filter(
            clubroom=clubroom, revoked_at__isnull=True, role=OWNER
        ).select_related("user")
    }
    for user_id, check_in in latest_by_user.items():
        users_by_id.setdefault(user_id, check_in.user)

    per_user = []
    for user_id, user in sorted(users_by_id.items(), key=lambda item: item[1].username):
        row = per_user_rows.get(
            user_id,
            {
                "user_id": user_id,
                "user__username": user.username,
                "mood": None,
                "energy": None,
                "closeness": None,
                "count": 0,
            },
        )
        latest = latest_by_user.get(user_id)
        per_user.append(
            {
                **row,
                "user": user,
                "latest": latest,
                "latest_label": check_in_when_label(latest, day),
                "checked_in_today": bool(latest is not None and latest.date == day),
            }
        )
    total = check_ins.count()

    def score(value):
        return max(0, min(100, round((value or 0) / 5 * 100)))

    return {
        "start": start,
        "end": day,
        "overall": overall,
        "overall_pct": {key: score(overall[key]) for key in ("mood", "energy", "closeness")},
        "per_user": per_user,
        "total": total,
    }


def weekly_review(clubroom, user, days: int = 7):
    start = today() - timedelta(days=days - 1)
    check_ins = CheckIn.objects.filter(clubroom=clubroom, user=user, date__gte=start)
    return {
        "start": start,
        "end": today(),
        "count": check_ins.count(),
        "averages": check_ins.aggregate(
            mood=Avg("mood"), energy=Avg("energy"), closeness=Avg("closeness")
        ),
    }


def toggle_weekly_review(*, clubroom, user) -> bool:
    _require_lounge_member(clubroom, user, write=True)
    opt_in, created = WeeklyReviewOptIn.objects.get_or_create(clubroom=clubroom, user=user)
    if not created:
        opt_in.delete()
        return False
    return True


def has_weekly_review(clubroom, user) -> bool:
    return WeeklyReviewOptIn.objects.filter(clubroom=clubroom, user=user).exists()


def set_safe_mode(*, user, active: bool) -> int:
    user.is_safe_mode_active = active
    user.save(update_fields=["is_safe_mode_active"])
    if not active:
        return deliver_queued_notifications(user)
    return 0


def check_in_today(clubroom, user):
    return CheckIn.objects.filter(clubroom=clubroom, user=user, date=today()).first()


def recent_notifications(user, limit: int = 10):
    from apps.feed.services import delivered_notifications

    return delivered_notifications(user, limit)


def queued_count(user) -> int:
    from apps.feed.services import queued_notification_count

    return queued_notification_count(user)


def next_action(*, clubroom, user, now=None):
    from django.urls import reverse
    from django.utils import timezone

    from apps.capsules.services import openable_for
    from apps.moments.models import DailyAnswer, DailyChoice

    now = now or timezone.now()
    day = timezone.localdate(now)
    capsule = openable_for(clubroom=clubroom, user=user).first()
    if capsule:
        return {
            "key": "capsule",
            "title": "Eine Kapsel wartet",
            "text": f"Von {capsule.author.display_label}, bereit seit {capsule.unlock_at:%d.%m.%Y}.",
            "url": reverse("capsules:index"),
            "icon": "capsule",
        }
    membership = Membership.objects.filter(
        clubroom=clubroom, user=user, revoked_at__isnull=True
    ).first()
    if membership is not None and membership.role == "owner":
        from apps.profiles.services import get_progress, onboarding_missing

        progress = get_progress(clubroom, user)
        incomplete = progress is None or progress.completed_at is None
        missing = onboarding_missing(clubroom, user, progress) if incomplete else []
        if incomplete and missing:
            return {
                "key": "onboarding",
                "title": "Euer Startpunkt wartet",
                "text": "Ein paar Angaben zu dir und ein Start-Checkin für die Lounge.",
                "url": reverse("profiles:onboarding"),
                "icon": "onboarding",
            }
    if not DailyAnswer.objects.filter(clubroom=clubroom, user=user, date=day).exists():
        return {
            "key": "daily_question",
            "title": "Heute wartet eine Frage",
            "text": "Eine kleine Antwort für euren Tag.",
            "url": reverse("moments:index"),
            "icon": "question",
        }
    if not DailyChoice.objects.filter(clubroom=clubroom, user=user, date=day).exists():
        return {
            "key": "sync",
            "title": "Gleichklang für heute",
            "text": "Zwei Taps – und ihr seht, ob ihr gleich liegt.",
            "url": f"{reverse('moments:index')}#gleichklang",
            "icon": "sync",
        }
    if CheckIn.objects.filter(clubroom=clubroom, user=user, date=day).exists() is False:
        return {
            "key": "checkin",
            "title": "Wie geht es dir heute?",
            "text": "Ein Check-in für Stimmung, Energie und Nähe.",
            "url": f"{reverse('lounge:index')}#checkin",
            "icon": "checkin",
        }
    from apps.calendar.services import next_pitch

    pitch = next_pitch(clubroom, now=now)
    if pitch is not None and pitch.start_at > now + timedelta(hours=48):
        pitch = None
    if pitch:
        from apps.calendar.services import countdown_for

        countdown = countdown_for(pitch.start_at, now=now)
        return {
            "key": "pitch",
            "title": "Bald ist euer Pitch",
            "text": (
                f"{pitch.title} · {pitch.start_at:%d.%m. %H:%M} · "
                f"noch {countdown['days']} Tage {countdown['hours']} Stunden"
            ),
            "url": reverse("calendar:index"),
            "icon": "calendar",
        }
    if has_weekly_review(clubroom, user):
        return {
            "key": "review",
            "title": "Euer Wochenrückblick",
            "text": "Schaut zurück auf das, was in den letzten Tagen entstanden ist.",
            "url": reverse("moments:review"),
            "icon": "review",
        }
    from apps.gallery.models import GalleryImage

    memory = GalleryImage.objects.filter(album__clubroom=clubroom).select_related("album").first()
    if memory:
        return {
            "key": "memory",
            "title": "Eine Erinnerung aus eurem Museum",
            "text": "Ein Bild wartet darauf, wieder gesehen zu werden.",
            "url": reverse("gallery:index"),
            "icon": "image",
        }
    return None
