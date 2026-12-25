import secrets

from apps.feed.models import (
    DELIVERY_GROUP,
    EVENT_BLIND_ANSWER,
    EVENT_BLIND_BOUNDARY,
    EVENT_BLIND_GUESS,
    EVENT_BLIND_REVEALED,
    EVENT_BLIND_ROUND_STARTED,
    EVENT_BREAK_GLASS_ACCESS,
    EVENT_CAPSULE_OPENED,
    EVENT_CAPSULE_READY,
    EVENT_CAPSULE_REVOKED,
    EVENT_CAPSULE_SEALED,
    EVENT_CHALLENGE_ABORTED,
    EVENT_CHALLENGE_COMPLETED,
    EVENT_CHALLENGE_STARTED,
    EVENT_CHECKIN_CREATED,
    EVENT_CLUBROOM_CREATED,
    EVENT_DATE_NIGHT_ACCEPTED,
    EVENT_DATE_NIGHT_CANCELLED,
    EVENT_DATE_NIGHT_DECLINED,
    EVENT_DATE_NIGHT_PROPOSED,
    EVENT_DEAL_CANCELLED,
    EVENT_DEAL_DECLINED,
    EVENT_DEAL_EXPIRED,
    EVENT_DEAL_PROPOSED,
    EVENT_DEAL_REVEALED,
    EVENT_MATCH_RELEASED,
    EVENT_MEMBER_JOINED,
    EVENT_MEMBER_REMOVED,
    EVENT_MESSAGE_CREATED,
    EVENT_MISSION_ACCEPTED,
    EVENT_MISSION_COMPLETED,
    EVENT_MISSION_DECLINED,
    EVENT_MISSION_PROPOSED,
    EVENT_PITCH_ACCEPTED,
    EVENT_PITCH_CANCELLED,
    EVENT_PITCH_DECLINED,
    EVENT_PITCH_PROPOSED,
    EVENT_PROFILE_COMPLETED,
    EVENT_PROFILE_REMINDER,
    EVENT_ROUND_ENDED,
    EVENT_ROUND_STARTED,
    EVENT_SURPRISE_READY,
    EVENT_TALK_ACCEPTED,
    EVENT_TALK_CANCELLED,
    EVENT_TALK_DECLINED,
    EVENT_TALK_ENDED,
    EVENT_TALK_INVITED,
    EVENT_TALK_STARTED,
    EVENT_WISH_CONFIRMED,
    EVENT_WISH_CREATED,
    EVENT_WISH_DECIDED,
    EVENT_WISH_FULFILLED,
    EVENT_WISH_RESPONDED,
    EVENT_WISH_SHARED,
    PROVIDER_TELEGRAM,
    NotificationChannel,
)

EVENT_CATEGORY_CHOICES = (
    ("alltag", "Alltag"),
    ("naehe", "Nähe"),
    ("erinnerungen", "Erinnerungen"),
    ("sicherheit", "Sicherheit"),
)

EVENT_CATEGORY_BY_TYPE = {
    **{
        event_type: "alltag"
        for event_type in (
            EVENT_CLUBROOM_CREATED,
            EVENT_MEMBER_JOINED,
            EVENT_MEMBER_REMOVED,
            EVENT_CHECKIN_CREATED,
            EVENT_MESSAGE_CREATED,
            EVENT_PROFILE_COMPLETED,
            EVENT_PROFILE_REMINDER,
        )
    },
    **{
        event_type: "naehe"
        for event_type in (
            EVENT_WISH_CREATED,
            EVENT_WISH_SHARED,
            EVENT_WISH_DECIDED,
            EVENT_WISH_RESPONDED,
            EVENT_WISH_FULFILLED,
            EVENT_WISH_CONFIRMED,
            EVENT_MATCH_RELEASED,
            EVENT_ROUND_STARTED,
            EVENT_BLIND_ROUND_STARTED,
            EVENT_BLIND_ANSWER,
            EVENT_BLIND_BOUNDARY,
            EVENT_BLIND_GUESS,
            EVENT_BLIND_REVEALED,
            EVENT_ROUND_ENDED,
            EVENT_DEAL_PROPOSED,
            EVENT_DEAL_REVEALED,
            EVENT_DEAL_DECLINED,
            EVENT_DEAL_EXPIRED,
            EVENT_DEAL_CANCELLED,
            EVENT_DATE_NIGHT_PROPOSED,
            EVENT_DATE_NIGHT_ACCEPTED,
            EVENT_DATE_NIGHT_DECLINED,
            EVENT_DATE_NIGHT_CANCELLED,
            EVENT_PITCH_PROPOSED,
            EVENT_PITCH_ACCEPTED,
            EVENT_PITCH_DECLINED,
            EVENT_PITCH_CANCELLED,
            EVENT_TALK_INVITED,
            EVENT_TALK_ACCEPTED,
            EVENT_TALK_DECLINED,
            EVENT_TALK_CANCELLED,
            EVENT_TALK_STARTED,
            EVENT_TALK_ENDED,
            EVENT_SURPRISE_READY,
        )
    },
    **{
        event_type: "erinnerungen"
        for event_type in (
            EVENT_CAPSULE_SEALED,
            EVENT_CAPSULE_READY,
            EVENT_CAPSULE_OPENED,
            EVENT_CAPSULE_REVOKED,
            EVENT_CHALLENGE_STARTED,
            EVENT_CHALLENGE_COMPLETED,
            EVENT_CHALLENGE_ABORTED,
            EVENT_MISSION_PROPOSED,
            EVENT_MISSION_ACCEPTED,
            EVENT_MISSION_DECLINED,
            EVENT_MISSION_COMPLETED,
        )
    },
    EVENT_BREAK_GLASS_ACCESS: "sicherheit",
}

EVENT_CATEGORY_KEYS = tuple(key for key, _ in EVENT_CATEGORY_CHOICES)


def event_category(event_type: str) -> str | None:
    return EVENT_CATEGORY_BY_TYPE.get(event_type)


def channel_allows_event(channel: NotificationChannel, event_type: str) -> bool:
    category = event_category(event_type)
    if category is None:
        return False
    selected = set(channel.event_categories or [])
    return not selected or category in selected


def group_target(channel: NotificationChannel) -> str | None:
    target = str(channel.get_config().get("default_target") or "").strip()
    try:
        if int(target) >= 0:
            return None
    except (TypeError, ValueError):
        return None
    return target


def active_group_channel(clubroom, event_type: str) -> NotificationChannel | None:
    channel = NotificationChannel.objects.filter(
        clubroom=clubroom,
        provider=PROVIDER_TELEGRAM,
        delivery_mode=DELIVERY_GROUP,
        is_enabled=True,
    ).first()
    if channel is None or group_target(channel) is None:
        return None
    if not channel_allows_event(channel, event_type):
        return None
    return channel


def dispatch_group_event(*, channel: NotificationChannel, event_type: str) -> bool:
    from apps.feed.delivery import notification_text, send_via_channel

    target = group_target(channel)
    if target is None:
        return False
    return send_via_channel(channel, target, notification_text(event_type))


def ensure_group_setup_code(channel: NotificationChannel) -> str:
    config = channel.get_config()
    code = (config.get("group_setup_code") or "").strip()
    if not code:
        code = secrets.token_urlsafe(12)
        config["group_setup_code"] = code
        channel.set_config(config)
        channel.save(update_fields=["config", "updated_at"])
    return code


def rotate_group_setup_code(channel: NotificationChannel) -> str:
    config = channel.get_config()
    code = secrets.token_urlsafe(12)
    config["group_setup_code"] = code
    channel.set_config(config)
    channel.save(update_fields=["config", "updated_at"])
    return code
