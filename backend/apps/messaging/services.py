from apps.messaging.models import KIND_SYSTEM, Message


def post_system_message(*, clubroom, sender, body: str) -> Message:
    return Message.objects.create(
        clubroom=clubroom,
        sender=sender,
        kind=KIND_SYSTEM,
        body=body,
    )
