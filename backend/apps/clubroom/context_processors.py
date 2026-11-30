from apps.clubroom.permissions import GUEST, OWNER
from apps.clubroom.services import active_membership_for
from apps.core.permissions import is_platform_admin
from apps.crisis.services import active_crisis_session
from apps.messaging.models import Message


def navigation(request):
    if not request.user.is_authenticated:
        return {
            "nav_membership": None,
            "nav_modules": {},
            "nav_date_night_available": False,
            "nav_preferences_available": False,
            "nav_crisis_session": None,
        }
    if request.user.is_staff:
        return {
            "nav_membership": None,
            "nav_modules": {},
            "nav_admin_account": True,
            "nav_date_night_available": False,
            "nav_preferences_available": False,
            "nav_crisis_session": None,
        }
    membership = active_membership_for(request.user)
    unread_messages = 0
    if membership is not None and membership.has_module_access("messages"):
        unread_messages = (
            Message.objects.filter(
                clubroom=membership.clubroom,
                deleted_at__isnull=True,
                read_at__isnull=True,
            )
            .exclude(sender=request.user)
            .count()
        )
    crisis_session = (
        active_crisis_session(membership.clubroom)
        if membership is not None and membership.has_module_access("lounge")
        else None
    )
    return {
        "nav_membership": membership,
        "nav_modules": (
            membership.effective_module_permissions() if membership is not None else {}
        ),
        "nav_unread_messages": unread_messages,
        "nav_is_platform_admin": is_platform_admin(request.user),
        "nav_date_night_available": (
            membership is not None
            and membership.role == OWNER
            and membership.has_module_access("calendar")
        ),
        "nav_preferences_available": (
            membership is not None
            and membership.role != GUEST
            and membership.has_module_access("preferences")
        ),
        "nav_crisis_session": crisis_session,
    }
