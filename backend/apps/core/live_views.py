from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from django.utils.cache import add_never_cache_headers
from django.views.decorators.cache import never_cache

from apps.calendar.models import STATUS_PROPOSED, DateNight
from apps.clubroom.permissions import OWNER
from apps.clubroom.services import active_membership_for
from apps.core.live import fingerprint, live_response
from apps.core.presence import partner_presence_for, presence_version
from apps.deep_talk.models import MODE_CRISIS, TalkSession
from apps.feed.models import EVENT_MESSAGE_CREATED, Notification
from apps.feed.notices import link_for_event
from apps.messaging.models import Message


@login_required
@never_cache
def header_live(request):
    membership = active_membership_for(request.user)
    if membership is None:
        response = HttpResponse(status=204)
        add_never_cache_headers(response)
        response["Vary"] = "Cookie"
        return response

    clubroom = membership.clubroom
    unread_messages = Message.objects.filter(
        clubroom=clubroom,
        deleted_at__isnull=True,
        read_at__isnull=True,
    ).exclude(sender=request.user)
    unseen_notifications = Notification.objects.filter(
        user=request.user,
        delivered_at__isnull=False,
        seen_at__isnull=True,
        inapp_suppressed=False,
    ).exclude(event_type=EVENT_MESSAGE_CREATED)
    crisis_sessions = TalkSession.objects.filter(
        clubroom=clubroom,
        mode=MODE_CRISIS,
        ended_at__isnull=True,
    )
    presence = partner_presence_for(membership, request.user)
    pending_date_nights = 0
    if membership.role == OWNER and membership.has_module_access("calendar"):
        pending_date_nights = (
            DateNight.objects.filter(
                clubroom=clubroom,
                status=STATUS_PROPOSED,
            )
            .exclude(proposed_by=request.user)
            .count()
        )
    version = fingerprint(
        unread_messages,
        unseen_notifications,
        crisis_sessions,
        extra=(
            f"user:{request.user.pk}:presence:{presence_version(presence)}:"
            f"datenight:{pending_date_nights}"
        ),
    )
    notice = unseen_notifications.order_by("created_at", "id").first()
    if notice is not None and not notice.link_path:
        notice.link_path = link_for_event(notice.event_type)

    return live_response(
        request,
        template="includes/_header_live.html",
        context={
            "unread_count": unread_messages.count(),
            "datenight_pending": pending_date_nights,
            "notice": notice,
            "nav_crisis_session": crisis_sessions.first(),
            "partner_presence": presence,
        },
        version=version,
    )
