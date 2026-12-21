from django.db import migrations

RUBRICS = [
    (
        "alltag",
        "Alltag",
        "Was trägt uns im Alltag?",
        "Alles, was euren gemeinsamen Alltag trägt – vom täglichen Check-in bis zur Chronik.",
    ),
    (
        "naehe",
        "Nähe",
        "Was bringt uns einander näher?",
        "Gemeinsame Zeit, Spiele und Gesten, die euch einander näher bringen.",
    ),
    (
        "gespraech",
        "Gespräch",
        "Was müssen wir besprechen oder voneinander wissen?",
        "Werkzeuge und Anlässe, um miteinander zu sprechen und einander besser zu verstehen.",
    ),
    (
        "erinnern",
        "Erinnern & Anerkennen",
        "Was bleibt und was tut gut?",
        "Momente, Bilder, Dank und Anerkennung – das, was bleibt und gut tut.",
    ),
]


def seed_rubric_copy(apps, schema_editor):
    RubricCopy = apps.get_model("pages", "RubricCopy")
    for slug, title, claim, description in RUBRICS:
        RubricCopy.objects.get_or_create(
            slug=slug,
            defaults={
                "title": title,
                "claim": claim,
                "description": description,
            },
        )


class Migration(migrations.Migration):
    dependencies = [
        ("pages", "0010_rubriccopy_landingsettings_rubrics_intro_and_more"),
    ]

    operations = [
        migrations.RunPython(seed_rubric_copy, migrations.RunPython.noop),
    ]
