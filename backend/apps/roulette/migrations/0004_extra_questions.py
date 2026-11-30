import json

from django.db import migrations

DEFAULT_RULE = {
    "full": [["ja", "ja"]],
    "partial": [["ja", "vielleicht"], ["vielleicht", "ja"], ["vielleicht", "vielleicht"]],
}

EXTRA = {
    "A": [
        "Möchtest du, dass wir öfter gemeinsame Pläne für die Woche machen?",
        "Wünschst du dir, dass ich dir öfter zuhöre, ohne sofort eine Lösung zu suchen?",
    ],
    "B": [
        "Möchtest du, dass wir uns bewusst Zeit für Nähe ohne Ablenkung nehmen?",
        "Ist es für dich schön, wenn ich frage, welche Berührung sich gerade gut anfühlt?",
    ],
    "C": [
        "Möchtest du nach einer Szene ein festes Nachgespräch?",
        "Reizt dich eine Szene, die mit einer klaren Geste beginnt?",
    ],
    "D": [
        "Möchtest du, dass wir vor neuen Dingen immer erst eine Pause zum Nachfragen machen?",
        "Reizt dich mehr gemeinsame Neugier als ein bestimmtes Ziel?",
    ],
}


def seed_extra(apps, schema_editor):
    Deck = apps.get_model("roulette", "Deck")
    Question = apps.get_model("roulette", "Question")
    for code, texts in EXTRA.items():
        deck = Deck.objects.filter(code=code, clubroom__isnull=True).first()
        if deck is None:
            continue
        for offset, text in enumerate(texts, start=11):
            Question.objects.get_or_create(
                deck=deck,
                order=offset,
                defaults={
                    "text": text,
                    "answer_type": "choice",
                    "match_rule": json.loads(json.dumps(DEFAULT_RULE)),
                },
            )


class Migration(migrations.Migration):
    dependencies = [
        ("roulette", "0003_deck_clubroom_alter_deck_code_and_more"),
    ]

    operations = [
        migrations.RunPython(seed_extra, migrations.RunPython.noop),
    ]
