from django.db import migrations

TRAITS = [
    ("like", "alltag", "kleine Rituale im Alltag", 10),
    ("like", "alltag", "entspannte Sonntagmorgen", 20),
    ("like", "alltag", "zusammen kochen", 30),
    ("like", "alltag", "klare Absprachen", 40),
    ("like", "alltag", "Ordnung, die sich gut anfühlt", 50),
    ("like", "naehe", "lange Umarmungen", 10),
    ("like", "naehe", "Hand in Hand gehen", 20),
    ("like", "naehe", "Kuscheln auf dem Sofa", 30),
    ("like", "naehe", "Nähe ohne Eile", 40),
    ("like", "naehe", "sanfte Berührungen", 50),
    ("like", "kommunikation", "offene Gespräche", 10),
    ("like", "kommunikation", "zuhören ohne Ratschläge", 20),
    ("like", "kommunikation", "ehrliches Feedback", 30),
    ("like", "kommunikation", "nachfragen statt vermuten", 40),
    ("like", "zeit", "gemeinsame Ausflüge", 10),
    ("like", "zeit", "Spieleabend zu zweit", 20),
    ("like", "zeit", "Spaziergang am Abend", 30),
    ("like", "zeit", "gemeinsam Neues ausprobieren", 40),
    ("like", "werte", "Verlässlichkeit", 10),
    ("like", "werte", "Wertschätzung", 20),
    ("like", "werte", "Ehrlichkeit", 30),
    ("like", "werte", "Geduld", 40),
    ("like", "freizeit", "Musik entdecken", 10),
    ("like", "freizeit", "Zeit in der Natur", 20),
    ("like", "freizeit", "Reisen", 30),
    ("like", "freizeit", "Sport", 40),
    ("like", "freizeit", "Lesen", 50),
    ("like", "freizeit", "Kreativ sein", 60),
    ("dislike", "alltag", "Pläne in letzter Minute", 10),
    ("dislike", "alltag", "ständige Unruhe", 20),
    ("dislike", "alltag", "ungeklärte Aufgaben", 30),
    ("dislike", "alltag", "zu wenig Pausen", 40),
    ("dislike", "streit", "Vorwürfe statt Fragen", 10),
    ("dislike", "streit", "Schweigen als Strafe", 20),
    ("dislike", "streit", "laute Auseinandersetzungen", 30),
    ("dislike", "streit", "alte Themen aufwärmen", 40),
    ("dislike", "naehe", "Nähe erzwingen", 10),
    ("dislike", "naehe", "Druck bei Zärtlichkeit", 20),
    ("dislike", "naehe", "Kälte im Umgang", 30),
    ("dislike", "naehe", "Sarkasmus bei ernsten Themen", 40),
    ("dislike", "planung", "unverbindliche Zusagen", 10),
    ("dislike", "planung", "Überraschungen ohne Absprache", 20),
    ("dislike", "planung", "Termine ohne Puffer", 30),
    ("dislike", "planung", "Entscheidungen über den Kopf hinweg", 40),
]


def seed(apps, schema_editor):
    TraitCatalogItem = apps.get_model("profiles", "TraitCatalogItem")
    for polarity, category, label, order in TRAITS:
        key = f"{polarity}-{category}-{order}"
        TraitCatalogItem.objects.update_or_create(
            key=key,
            defaults={
                "label": label,
                "polarity": polarity,
                "category": category,
                "order": order,
                "is_active": True,
            },
        )


def unseed(apps, schema_editor):
    TraitCatalogItem = apps.get_model("profiles", "TraitCatalogItem")
    keys = [f"{polarity}-{category}-{order}" for polarity, category, _label, order in TRAITS]
    TraitCatalogItem.objects.filter(key__in=keys).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("profiles", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(seed, unseed),
    ]
