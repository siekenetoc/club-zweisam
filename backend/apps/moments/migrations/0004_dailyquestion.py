from django.db import migrations, models

QUESTIONS = [
    "Wann hast du dich zuletzt von mir gesehen gefühlt?",
    "Was brauchst du gerade, um dich sicher zu fühlen?",
    "Welche kleine Geste von mir bleibt dir im Kopf?",
    "Was möchtest du mir diese Woche sagen?",
    "Wobei fühlst du dich mit mir am meisten du selbst?",
    "Was hilft dir, wenn du dich zurückziehst?",
    "Welche Erinnerung an uns möchtest du öfter haben?",
    "Was schätzt du an uns, das nicht offensichtlich ist?",
    "Wann hast du zuletzt Neugier auf mich gespürt?",
    "Was brauchst du nach einem langen Tag?",
]


def seed(apps, schema_editor):
    DailyQuestion = apps.get_model("moments", "DailyQuestion")
    for text in QUESTIONS:
        DailyQuestion.objects.get_or_create(text=text, defaults={"is_active": True})


class Migration(migrations.Migration):
    dependencies = [
        ("moments", "0003_seed_sync_prompts"),
    ]

    operations = [
        migrations.CreateModel(
            name="DailyQuestion",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
                    ),
                ),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("text", models.CharField(max_length=200)),
                ("is_active", models.BooleanField(default=True)),
            ],
            options={
                "verbose_name": "Tagesfrage",
                "verbose_name_plural": "Tagesfragen",
                "ordering": ["id"],
            },
        ),
        migrations.RunPython(seed, migrations.RunPython.noop),
    ]
