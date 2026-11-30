from datetime import timedelta

from django.db.models import Avg
from django.utils import timezone

from apps.calendar.models import KIND_EVENT, CalendarEntry
from apps.capsules.models import TimeCapsule
from apps.gallery.models import GalleryImage
from apps.lounge.models import CheckIn
from apps.messaging.models import Message
from apps.moments.models import DailyAnswer
from apps.playbook.models import ChallengeRun
from apps.vitrine.models import SOURCE_MATCH, Commonality


def weekly_museum(clubroom, user, days=7):
    now = timezone.now()
    start = now - timedelta(days=days - 1)
    start_day = timezone.localdate(start)
    check_ins = CheckIn.objects.filter(clubroom=clubroom, date__gte=start_day)
    gallery = list(
        GalleryImage.objects.filter(album__clubroom=clubroom, created_at__gte=start)
        .select_related("album")
        .order_by("-created_at")[:6]
    )
    commonalities = []
    for commonality in Commonality.objects.filter(
        clubroom=clubroom, source_type=SOURCE_MATCH, created_at__gte=start
    ):
        from apps.roulette.models import Match

        match = Match.objects.filter(pk=commonality.source_id).select_related("question").first()
        if match is not None:
            commonalities.append(
                {"category": commonality.category, "question": match.question.text}
            )
    challenges = list(
        ChallengeRun.objects.filter(clubroom=clubroom, completed_at__gte=start)
        .select_related("challenge")
        .order_by("-completed_at")
    )
    capsules = list(
        TimeCapsule.objects.filter(clubroom=clubroom, opened_at__gte=start)
        .select_related("author")
        .order_by("-opened_at")
    )
    pitches = list(
        CalendarEntry.objects.filter(
            clubroom=clubroom,
            kind=KIND_EVENT,
            start_at__gte=start,
            start_at__lte=now,
        ).order_by("-start_at")
    )
    messages_count = Message.objects.filter(
        clubroom=clubroom, created_at__gte=start, deleted_at__isnull=True
    ).count()
    daily_answers = DailyAnswer.objects.filter(clubroom=clubroom, date__gte=start_day).count()
    return {
        "start": start,
        "end": now,
        "check_ins": check_ins,
        "check_in_count": check_ins.count(),
        "check_in_averages": check_ins.aggregate(
            mood=Avg("mood"), energy=Avg("energy"), closeness=Avg("closeness")
        ),
        "gallery": gallery,
        "commonalities": commonalities,
        "challenges": challenges,
        "capsules": capsules,
        "pitches": pitches,
        "messages_count": messages_count,
        "daily_answers": daily_answers,
    }
