from django.db import migrations

PROMPTS = [
    ("Berg oder Meer?", "Berg", "Meer"),
    ("Frühstück oder Abendessen?", "Frühstück", "Abendessen"),
    ("Planen oder spontan?", "Planen", "Spontan"),
    ("Filmabend oder Spaziergang?", "Filmabend", "Spaziergang"),
    ("Kuscheln oder Reden?", "Kuscheln", "Reden"),
    ("Kaffee oder Tee?", "Kaffee", "Tee"),
    ("Stadt oder Land?", "Stadt", "Land"),
    ("Frühaufsteher oder Nachteule?", "Frühaufsteher", "Nachteule"),
    ("Lieber kochen oder essen gehen?", "Kochen", "Essen gehen"),
    ("Sommer oder Winter?", "Sommer", "Winter"),
    ("Buch oder Podcast?", "Buch", "Podcast"),
    ("Lieber zu Hause oder unterwegs?", "Zu Hause", "Unterwegs"),
    ("Musik oder Stille?", "Musik", "Stille"),
    ("Hund oder Katze?", "Hund", "Katze"),
    ("Lieber gemeinsam schweigen oder reden?", "Schweigen", "Reden"),
    ("Aufregend oder ruhig?", "Aufregend", "Ruhig"),
    ("Lieber früh oder spät essen?", "Früh", "Spät"),
    ("Meerwasser oder See?", "Meerwasser", "See"),
    ("Handschrift oder Tippen?", "Handschrift", "Tippen"),
    ("Lieber überraschen oder überrascht werden?", "Überraschen", "Überrascht werden"),
    ("Fenster auf oder zu?", "Offen", "Zu"),
    ("Lieber lange schlafen oder früh aufstehen?", "Lange schlafen", "Früh aufstehen"),
    ("Süß oder salzig?", "Süß", "Salzig"),
    ("Lieber allein reisen oder zu zweit?", "Allein", "Zu zweit"),
    ("Berge oder Wald?", "Berge", "Wald"),
    ("Lieber ein großes Fest oder ein kleiner Abend?", "Großes Fest", "Kleiner Abend"),
    ("Tee oder Kakao?", "Tee", "Kakao"),
    ("Lieber laut lachen oder leise kichern?", "Laut lachen", "Leise kichern"),
    ("Lieber jetzt oder später?", "Jetzt", "Später"),
    ("Lieber Nähe oder Freiraum?", "Nähe", "Freiraum"),
]


def seed(apps, schema_editor):
    SyncPrompt = apps.get_model("moments", "SyncPrompt")
    for text, option_a, option_b in PROMPTS:
        SyncPrompt.objects.update_or_create(
            text=text,
            defaults={"option_a": option_a, "option_b": option_b, "is_active": True},
        )


class Migration(migrations.Migration):
    dependencies = [
        ("moments", "0002_syncprompt_dailychoice"),
    ]

    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
