from django.db import migrations, models
from django.utils import timezone


def mark_existing_seen(apps, schema_editor):
    Notification = apps.get_model("feed", "Notification")
    Notification.objects.filter(seen_at__isnull=True, delivered_at__isnull=False).update(
        seen_at=timezone.now()
    )


class Migration(migrations.Migration):

    dependencies = [
        ("feed", "0012_alter_feedevent_event_type_and_more"),
    ]

    operations = [
        migrations.AddField(
            model_name="notification",
            name="link_path",
            field=models.CharField(blank=True, max_length=255),
        ),
        migrations.AddField(
            model_name="notification",
            name="seen_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddIndex(
            model_name="notification",
            index=models.Index(fields=["user", "seen_at"], name="feed_notifi_user_id_8bc75b_idx"),
        ),
        migrations.RunPython(mark_existing_seen, migrations.RunPython.noop),
    ]
