from django.db import migrations


def seed_participants(apps, schema_editor):
    TalkSession = apps.get_model("deep_talk", "TalkSession")
    TalkParticipant = apps.get_model("deep_talk", "TalkParticipant")
    Membership = apps.get_model("clubroom", "Membership")

    for session in TalkSession.objects.filter(ended_at__isnull=True):
        owners = Membership.objects.filter(
            clubroom_id=session.clubroom_id,
            role="owner",
            revoked_at__isnull=True,
        ).values_list("user_id", flat=True)
        for user_id in owners:
            TalkParticipant.objects.get_or_create(
                session_id=session.pk,
                user_id=user_id,
                defaults={
                    "role": "owner",
                    "invited_at": session.started_at,
                    "joined_at": (session.started_at if user_id == session.started_by_id else None),
                    "last_seen_at": (
                        session.started_at if user_id == session.started_by_id else None
                    ),
                },
            )


class Migration(migrations.Migration):

    dependencies = [
        ("deep_talk", "0003_talkinvitation_talkparticipant"),
        ("clubroom", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(seed_participants, migrations.RunPython.noop),
    ]
