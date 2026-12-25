from django.conf import settings
from django.db import OperationalError, ProgrammingError

from apps.core.permissions import is_platform_admin


def live(request):
    return {
        "live_updates_enabled": getattr(settings, "LIVE_UPDATES_ENABLED", True),
        "live_poll_default_ms": getattr(settings, "LIVE_POLL_DEFAULT_MS", 4000),
        "live_poll_fast_ms": getattr(settings, "LIVE_POLL_FAST_MS", 2000),
        "live_poll_slow_ms": getattr(settings, "LIVE_POLL_SLOW_MS", 10000),
    }


def version(request):
    return {
        "app_version": getattr(settings, "APP_VERSION", "0.0.0"),
        "app_commit": getattr(settings, "GIT_COMMIT", "unknown"),
        "app_environment": getattr(settings, "SITE_ENV", "dev"),
        "is_platform_admin": is_platform_admin(request.user),
    }


def surprise_announcement(request):
    empty = {
        "surprise_announcement": None,
        "surprise_announcement_poll": False,
        "surprise_announcement_version": "",
    }
    if not request.user.is_authenticated or request.user.is_staff:
        return empty
    match = getattr(request, "resolver_match", None)
    if match is None or match.namespace != "lounge" or match.url_name != "index":
        return empty
    from apps.clubroom.permissions import OWNER
    from apps.clubroom.services import active_membership_for

    membership = active_membership_for(request.user)
    if (
        membership is None
        or membership.role != OWNER
        or not membership.has_module_access("calendar")
    ):
        return empty
    try:
        from apps.calendar.surprises import (
            ensure_events_for_clubroom,
            lounge_announcement_context,
        )

        ensure_events_for_clubroom(membership.clubroom)
        announcement, version = lounge_announcement_context(
            membership.clubroom,
            request.user,
        )
    except (OperationalError, ProgrammingError):
        return empty
    return {
        "surprise_announcement": announcement,
        "surprise_announcement_poll": True,
        "surprise_announcement_version": version,
    }
