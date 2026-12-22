from apps.calendar.models import STATUS_PROPOSED, DateNight
from apps.clubroom.permissions import GUEST, OWNER
from apps.clubroom.services import active_membership_for
from apps.core.navigation import (
    active_destination_for_request,
    current_module_context,
    destination_by_key,
    resolve_rubrics,
    status_hints,
)
from apps.core.permissions import is_platform_admin
from apps.core.presence import partner_presence_for
from apps.crisis.services import active_crisis_session
from apps.messaging.models import Message


def _base_navigation():
    return {
        "nav_membership": None,
        "nav_modules": {},
        "nav_date_night_available": False,
        "nav_datenight_pending": 0,
        "nav_preferences_available": False,
        "nav_crisis_session": None,
        "partner_presence": None,
        "nav_rubrics": [],
        "nav_status_hints": [],
        "nav_module_context": None,
        "nav_current_destination_key": "",
        "nav_current_rubric_slug": "",
        "nav_current_subpage": "",
        "nav_lounge_available": False,
        "nav_messages_available": False,
        "nav_crisis_available": False,
    }


def navigation(request):
    if not request.user.is_authenticated:
        return _base_navigation()
    if request.user.is_staff:
        data = _base_navigation()
        data["nav_admin_account"] = True
        return data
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
    datenight_pending = 0
    if (
        membership is not None
        and membership.role == OWNER
        and membership.has_module_access("calendar")
    ):
        datenight_pending = (
            DateNight.objects.filter(
                clubroom=membership.clubroom,
                status=STATUS_PROPOSED,
            )
            .exclude(proposed_by=request.user)
            .count()
        )
    rubrics = resolve_rubrics(membership) if membership is not None else []
    hints = status_hints(membership, request.user, rubrics) if membership is not None else []
    module_context = current_module_context(request, rubrics) if membership is not None else None
    current_rubric, current_destination = (
        active_destination_for_request(request, rubrics) if membership is not None else (None, None)
    )
    _, lounge_destination = destination_by_key(rubrics, "lounge")
    _, messages_destination = destination_by_key(rubrics, "messages")
    data = {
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
        "nav_datenight_pending": datenight_pending,
        "nav_preferences_available": (
            membership is not None
            and membership.role != GUEST
            and membership.has_module_access("preferences")
        ),
        "nav_crisis_session": crisis_session,
        "partner_presence": partner_presence_for(membership, request.user),
        "nav_rubrics": rubrics,
        "nav_status_hints": hints,
        "nav_module_context": module_context,
        "nav_current_destination_key": (
            current_destination.key if current_destination is not None else ""
        ),
        "nav_current_rubric_slug": current_rubric.slug if current_rubric is not None else "",
        "nav_current_subpage": module_context["subpage"] if module_context else "",
        "nav_lounge_available": lounge_destination is not None,
        "nav_messages_available": messages_destination is not None,
        "nav_crisis_available": (membership is not None and membership.has_module_access("lounge")),
    }
    return data
