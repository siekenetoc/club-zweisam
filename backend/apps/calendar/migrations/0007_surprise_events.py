import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


def migrate_legacy_calendars(apps, schema_editor):
    from datetime import timedelta

    SurpriseEvent = apps.get_model("calendar", "SurpriseEvent")
    for event in SurpriseEvent.objects.all():
        length = max(int(event.length or 1), 1)
        event.end_date = event.start_date + timedelta(days=length - 1)
        event.kind = "advent"
        event.theme = ""
        event.status = "completed"
        event.is_system = False
        event.save(update_fields=["end_date", "kind", "theme", "status", "is_system"])


class Migration(migrations.Migration):

    dependencies = [
        ("calendar", "0006_alter_calendarentry_category_and_more"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.RenameModel(old_name="AdventCalendar", new_name="SurpriseEvent"),
        migrations.RenameModel(old_name="AdventDoor", new_name="SurpriseDoor"),
        migrations.RemoveConstraint(
            model_name="surprisedoor",
            name="unique_advent_door_day",
        ),
        migrations.RenameField(
            model_name="surprisedoor",
            old_name="calendar",
            new_name="event",
        ),
        migrations.AddField(
            model_name="surpriseevent",
            name="is_system",
            field=models.BooleanField(default=True),
        ),
        migrations.AddField(
            model_name="surpriseevent",
            name="kind",
            field=models.CharField(
                choices=[
                    ("weekend", "Wochenend-Überraschung"),
                    ("theme_week", "Themenwoche"),
                    ("advent", "Adventskalender"),
                ],
                default="weekend",
                max_length=16,
            ),
        ),
        migrations.AddField(
            model_name="surpriseevent",
            name="theme",
            field=models.CharField(blank=True, max_length=32),
        ),
        migrations.AddField(
            model_name="surpriseevent",
            name="end_date",
            field=models.DateField(null=True),
        ),
        migrations.AddField(
            model_name="surpriseevent",
            name="status",
            field=models.CharField(
                choices=[
                    ("active", "Aktiv"),
                    ("completed", "Abgeschlossen"),
                    ("cancelled", "Pausiert"),
                ],
                default="active",
                max_length=12,
            ),
        ),
        migrations.AlterField(
            model_name="surpriseevent",
            name="clubroom",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE,
                related_name="surprise_events",
                to="clubroom.clubroom",
            ),
        ),
        migrations.AlterField(
            model_name="surpriseevent",
            name="created_by",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="surprise_events",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AlterModelOptions(
            name="surpriseevent",
            options={
                "ordering": ["start_date", "id"],
                "verbose_name": "Überraschungs-Event",
                "verbose_name_plural": "Überraschungs-Events",
            },
        ),
        migrations.AddField(
            model_name="surprisedoor",
            name="category",
            field=models.CharField(
                blank=True,
                choices=[
                    ("geheimnis", "Geheimnis"),
                    ("erinnerung", "Erinnerung"),
                    ("grenze", "Grenze"),
                    ("wertschaetzung", "Wertschätzung"),
                    ("neugier", "Neugier"),
                    ("ritual", "Gemeinsames Ritual"),
                    ("dankbarkeit", "Dankbarkeit"),
                    ("leichtigkeit", "Leichtigkeit"),
                ],
                max_length=24,
            ),
        ),
        migrations.AddField(
            model_name="surprisedoor",
            name="prompt_family",
            field=models.CharField(blank=True, max_length=80),
        ),
        migrations.AddField(
            model_name="surprisedoor",
            name="skipped_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="surprisedoor",
            name="skipped_by",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="skipped_surprise_doors",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AddField(
            model_name="surprisedoor",
            name="notified_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AlterField(
            model_name="surprisedoor",
            name="event",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE,
                related_name="doors",
                to="calendar.surpriseevent",
            ),
        ),
        migrations.AlterField(
            model_name="surprisedoor",
            name="opened_by",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="opened_surprise_doors",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AlterModelOptions(
            name="surprisedoor",
            options={
                "ordering": ["day"],
                "verbose_name": "Überraschungs-Türchen",
                "verbose_name_plural": "Überraschungs-Türchen",
            },
        ),
        migrations.RunPython(migrate_legacy_calendars, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="surpriseevent",
            name="end_date",
            field=models.DateField(),
        ),
        migrations.RemoveField(
            model_name="surpriseevent",
            name="length",
        ),
        migrations.CreateModel(
            name="SurprisePrompt",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
                    ),
                ),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("family_key", models.CharField(db_index=True, max_length=80)),
                (
                    "category",
                    models.CharField(
                        choices=[
                            ("geheimnis", "Geheimnis"),
                            ("erinnerung", "Erinnerung"),
                            ("grenze", "Grenze"),
                            ("wertschaetzung", "Wertschätzung"),
                            ("neugier", "Neugier"),
                            ("ritual", "Gemeinsames Ritual"),
                            ("dankbarkeit", "Dankbarkeit"),
                            ("leichtigkeit", "Leichtigkeit"),
                        ],
                        max_length=24,
                    ),
                ),
                ("themes", models.JSONField(blank=True, default=list)),
                ("title", models.CharField(max_length=120)),
                ("text", models.CharField(max_length=400, unique=True)),
                ("is_active", models.BooleanField(default=True)),
            ],
            options={
                "verbose_name": "Überraschungs-Aufgabe",
                "verbose_name_plural": "Überraschungs-Aufgaben",
                "ordering": ["family_key", "id"],
            },
        ),
        migrations.CreateModel(
            name="SurprisePause",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
                    ),
                ),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                (
                    "clubroom",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="surprise_pauses",
                        to="clubroom.clubroom",
                    ),
                ),
                (
                    "user",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="surprise_pauses",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "verbose_name": "Überraschungs-Pause",
                "verbose_name_plural": "Überraschungs-Pausen",
            },
            bases=(models.Model,),
        ),
        migrations.AddConstraint(
            model_name="surprisepause",
            constraint=models.UniqueConstraint(
                fields=("clubroom", "user"), name="unique_surprise_pause_per_user"
            ),
        ),
        migrations.AddField(
            model_name="surprisedoor",
            name="source_prompt",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="doors",
                to="calendar.surpriseprompt",
            ),
        ),
        migrations.AddConstraint(
            model_name="surpriseevent",
            constraint=models.UniqueConstraint(
                condition=models.Q(("status", "active")),
                fields=("clubroom",),
                name="unique_active_surprise_event_per_clubroom",
            ),
        ),
        migrations.AddConstraint(
            model_name="surpriseevent",
            constraint=models.UniqueConstraint(
                condition=models.Q(("is_system", True)),
                fields=("clubroom", "kind", "start_date"),
                name="unique_system_surprise_event",
            ),
        ),
        migrations.AddConstraint(
            model_name="surprisedoor",
            constraint=models.UniqueConstraint(
                fields=("event", "day"), name="unique_surprise_door_day"
            ),
        ),
    ]
