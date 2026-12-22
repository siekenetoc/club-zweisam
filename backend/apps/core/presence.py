from datetime import timedelta

from django.conf import settings
from django.utils import timezone

from apps.clubroom.models import Membership
from apps.clubroom.permissions import OWNER

RELATIONSHIP_PATH_PREFIXES = (
    "/clubraum/",
    "/separee/",
    "/gemeinsamkeiten/",
    "/wuensche/",
    "/spielraum/",
    "/vitrine/",
    "/concierge/",
    "/playbook/",
    "/lounge/",
    "/logbuch/",
    "/deep-talk/",
    "/punkte/",
    "/kalender/",
    "/datenight/",
    "/stimmung/",
    "/nachrichten/",
    "/galerie/",
    "/erkenntnisse/",
    "/momente/",
    "/vorlieben/",
    "/profil/",
    "/willkommen/",
    "/vorschlaege/",
    "/zeitkapseln/",
)

PRESENCE_EXCLUDED_PATH_PARTS = (
    "/live/",
    "/api/",
    "/management/",
    "/admin/",
    "/accounts/",
    "/healthz",
    "/static/",
    "/media/",
)


def presence_ttl_seconds() -> int:
    return int(getattr(settings, "RELATIONSHIP_PRESENCE_TTL_SECONDS", 180))


def presence_write_seconds() -> int:
    return int(getattr(settings, "RELATIONSHIP_PRESENCE_WRITE_SECONDS", 60))


def mark_relationship_activity(user) -> None:
    if not getattr(user, "is_authenticated", False):
        return
    if getattr(user, "is_staff", False) or getattr(user, "is_safe_mode_active", False):
        return
    now = timezone.now()
    last = getattr(user, "relationship_active_at", None)
    if last is not None and (now - last).total_seconds() < presence_write_seconds():
        return
    from apps.accounts.models import User

    User.objects.filter(pk=user.pk).update(relationship_active_at=now)
    user.relationship_active_at = now


def partner_presence_for(membership, user):
    if membership is None:
        return None
    partner_membership = (
        Membership.objects.filter(
            clubroom=membership.clubroom,
            role=OWNER,
            revoked_at__isnull=True,
        )
        .exclude(user_id=user.id)
        .select_related("user")
        .order_by("user_id")
        .first()
    )
    if partner_membership is None:
        return None
    partner = partner_membership.user
    last_active = partner.relationship_active_at
    active = bool(
        last_active
        and not partner.is_safe_mode_active
        and last_active >= timezone.now() - timedelta(seconds=presence_ttl_seconds())
    )
    return {
        "active": active,
        "name": partner.display_label,
        "partner": partner,
        "last_active_at": last_active,
    }


def presence_version(presence) -> str:
    if not presence:
        return "none"
    last = presence.get("last_active_at")
    stamp = int(last.timestamp()) if last else 0
    return f"{presence['partner'].pk}:{1 if presence['active'] else 0}:{stamp}"
