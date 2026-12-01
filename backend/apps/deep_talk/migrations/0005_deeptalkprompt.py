from django.db import migrations, models

PROMPTS = [
    ("talk", "Was möchtest du sagen, ohne unterbrochen zu werden?"),
    ("talk", "Was brauchst du gerade von mir?"),
    ("talk", "Wann hast du dich zuletzt gesehen gefühlt?"),
    ("talk", "Welche Erwartung hast du an dieses Gespräch?"),
    ("talk", "Was möchtest du nicht hören?"),
    ("talk", "Was wäre ein gutes Ende für dieses Gespräch?"),
    ("repair", "Was hat dich verletzt – ohne Bewertung?"),
    ("repair", "Was brauchst du, um dich wieder sicher zu fühlen?"),
    ("repair", "Welchen Anteil übernehme ich?"),
    ("repair", "Was hilft dir, mir wieder zu vertrauen?"),
    ("repair", "Was sollten wir beim nächsten Mal anders machen?"),
    ("repair", "Was ist ein kleiner nächster Schritt?"),
]


def seed(apps, schema_editor):
    DeepTalkPrompt = apps.get_model("deep_talk", "DeepTalkPrompt")
    for mode, text in PROMPTS:
        DeepTalkPrompt.objects.get_or_create(mode=mode, text=text, defaults={"is_active": True})


class Migration(migrations.Migration):
    dependencies = [
        ("deep_talk", "0004_seed_active_session_participants"),
    ]

    operations = [
        migrations.CreateModel(
            name="DeepTalkPrompt",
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
                    "mode",
                    models.CharField(
                        choices=[("talk", "Gespräch"), ("repair", "Konflikt klären")],
                        max_length=16,
                    ),
                ),
                ("text", models.CharField(max_length=200)),
                ("is_active", models.BooleanField(default=True)),
            ],
            options={
                "verbose_name": "Deep-Talk-Leitfrage",
                "verbose_name_plural": "Deep-Talk-Leitfragen",
                "ordering": ["mode", "id"],
            },
        ),
        migrations.RunPython(seed, migrations.RunPython.noop),
    ]
