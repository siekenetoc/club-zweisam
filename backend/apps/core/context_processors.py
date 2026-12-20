from django.conf import settings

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
