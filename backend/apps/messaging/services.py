from apps.messaging.models import KIND_SYSTEM, Message


def post_system_message(
    *, clubroom, sender, body: str, link_path: str = "", link_label: str = ""
) -> Message:
    return Message.objects.create(
        clubroom=clubroom,
        sender=sender,
        kind=KIND_SYSTEM,
        body=body,
        link_path=link_path,
        link_label=link_label,
    )
