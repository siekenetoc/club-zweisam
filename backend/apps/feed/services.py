from django.db import transaction
from django.utils import timezone

from apps.clubroom.permissions import OWNER
from apps.feed.delivery import dispatch_notification
from apps.feed.models import (
    FeedEvent,
    Notification,
    notification_allowed,
    sanitize_metadata,
)
from apps.feed.notices import CHAT_NOTICE_EVENTS, CHAT_NOTICE_TEXT, link_for_event
from apps.feed.routing import active_group_channel, dispatch_group_event
from apps.messaging.services import post_system_message


def record_event(
    *,
    clubroom,
    event_type: str,
    actor=None,
    target_type: str = "",
    target_id: str | int = "",
    metadata: dict | None = None,
    notify: bool = True,
    notify_user_ids: list[int] | None = None,
    link_path: str = "",
    chat_notice: str | None = None,
    chat_link_label: str | None = None,
) -> FeedEvent:
    link_path = link_path or link_for_event(
        event_type, target_type=target_type, target_id=target_id
    )
    event = FeedEvent.objects.create(
        clubroom=clubroom,
        event_type=event_type,
        actor=actor,
        target_type=target_type,
        target_id=str(target_id),
        metadata=sanitize_metadata(metadata),
    )
    if notify:
        notify_members(
            clubroom=clubroom,
            event_type=event_type,
            exclude_user=actor,
            user_ids=notify_user_ids,
            link_path=link_path,
        )
        auto_notice = (
            event_type in CHAT_NOTICE_EVENTS and notify_user_ids is None and actor is not None
        )
        if actor is not None and (chat_notice is not None or auto_notice):
            partner_in_safe_mode = (
                clubroom.memberships.filter(
                    revoked_at__isnull=True,
                    role=OWNER,
                    user__is_safe_mode_active=True,
                )
                .exclude(user=actor)
                .exists()
            )
            if not partner_in_safe_mode:
                post_system_message(
                    clubroom=clubroom,
                    sender=actor,
                    body=(chat_notice if chat_notice is not None else CHAT_NOTICE_TEXT[event_type]),
                    link_path=link_path,
                    link_label=chat_link_label or "Ansehen",
                )
    return event


def notify_members(
    *,
    clubroom,
    event_type: str,
    exclude_user=None,
    user_ids=None,
    link_path: str = "",
) -> int:
    now = timezone.now()
    link_path = link_path or link_for_event(event_type)
    group_channel = active_group_channel(clubroom, event_type)
    if group_channel is not None:
        transaction.on_commit(
            lambda: dispatch_group_event(channel=group_channel, event_type=event_type)
        )
    notifications = []
    memberships = clubroom.memberships.filter(revoked_at__isnull=True).select_related("user")
    if user_ids is not None:
        memberships = memberships.filter(user_id__in=user_ids)
    for membership in memberships:
        if exclude_user is not None and membership.user_id == exclude_user.id:
            continue
        user = membership.user
        inapp_allowed = notification_allowed(user, clubroom, event_type, "inapp")
        email_fallback = bool(user.shared_email_fallback and (user.email or "").strip())
        if not inapp_allowed and not email_fallback:
            continue
        queued = user.is_safe_mode_active
        notifications.append(
            Notification(
                user=user,
                clubroom=clubroom,
                event_type=event_type,
                queued_during_safe_mode=queued,
                external_suppressed=group_channel is not None,
                shared_email_fallback=email_fallback,
                inapp_suppressed=not inapp_allowed,
                delivered_at=None if queued else now,
                link_path=link_path,
            )
        )
    created = Notification.objects.bulk_create(notifications)
    if created:
        transaction.on_commit(
            lambda: [dispatch_notification(notification) for notification in created]
        )
    return len(created)


def deliver_queued_notifications(user) -> int:
    delivered = 0
    with transaction.atomic():
        queued = list(
            Notification.objects.select_for_update().filter(user=user, delivered_at__isnull=True)
        )
        for notification in queued:
            notification.delivered_at = timezone.now()
            notification.save(update_fields=["delivered_at", "updated_at"])
            dispatch_notification(notification)
            delivered += 1
    return delivered


def delivered_notifications(user, limit: int = 10):
    return Notification.objects.filter(
        user=user, delivered_at__isnull=False, inapp_suppressed=False
    ).order_by("-created_at", "-id")[:limit]


def unseen_notifications(user, limit: int = 10):
    return Notification.objects.filter(
        user=user,
        delivered_at__isnull=False,
        seen_at__isnull=True,
        inapp_suppressed=False,
    ).order_by("created_at", "id")[:limit]


def mark_notification_seen(*, user, notification_id) -> bool:
    updated = Notification.objects.filter(
        pk=notification_id,
        user=user,
        seen_at__isnull=True,
    ).update(seen_at=timezone.now())
    return bool(updated)


def queued_notification_count(user) -> int:
    return Notification.objects.filter(
        user=user, delivered_at__isnull=True, inapp_suppressed=False
    ).count()
