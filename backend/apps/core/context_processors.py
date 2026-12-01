from django.conf import settings


def live(request):
    return {
        "live_updates_enabled": getattr(settings, "LIVE_UPDATES_ENABLED", True),
        "live_poll_default_ms": getattr(settings, "LIVE_POLL_DEFAULT_MS", 4000),
        "live_poll_fast_ms": getattr(settings, "LIVE_POLL_FAST_MS", 2000),
        "live_poll_slow_ms": getattr(settings, "LIVE_POLL_SLOW_MS", 10000),
    }
