from django.conf import settings
from django.utils import timezone


def prelaunch(request):
    launch_at = getattr(settings, "PLATFORM_LAUNCH_AT", None)
    launch_countdown = None
    if launch_at:
        remaining = launch_at - timezone.now()
        total_seconds = max(0, int(remaining.total_seconds()))
        if total_seconds > 0:
            launch_countdown = {
                "days": total_seconds // 86400,
                "hours": (total_seconds % 86400) // 3600,
                "minutes": (total_seconds % 3600) // 60,
                "seconds": total_seconds % 60,
            }
    return {
        "registration_enabled": getattr(settings, "REGISTRATION_ENABLED", True),
        "platform_launch_at": launch_at,
        "platform_launch_at_iso": launch_at.isoformat() if launch_at else "",
        "launch_countdown": launch_countdown,
    }
