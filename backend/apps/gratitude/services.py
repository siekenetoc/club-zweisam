import random

from apps.clubroom.models import Membership
from apps.clubroom.permissions import OWNER
from apps.gratitude.models import GratitudeEntry

DEFAULT_GRATITUDE_TEXTS = (
    "Danke, dass du da bist.",
    "Danke für deine Geduld.",
    "Danke für die kleinen Momente.",
)


def partner_owner_ids(*, clubroom, user):
    return list(
        Membership.objects.filter(
            clubroom=clubroom,
            revoked_at__isnull=True,
            role=OWNER,
        )
        .exclude(user=user)
        .values_list("user_id", flat=True)
    )


def random_partner_gratitude(*, clubroom, user):
    entries = list(
        GratitudeEntry.objects.filter(
            clubroom=clubroom,
            author_id__in=partner_owner_ids(clubroom=clubroom, user=user),
        ).select_related("author")
    )
    if not entries:
        return None
    entry = random.SystemRandom().choice(entries)
    return {
        "id": entry.pk,
        "author": entry.author,
        "text": entry.text,
        "intro": f"{entry.author.display_label} möchte dir Danke sagen:",
    }
