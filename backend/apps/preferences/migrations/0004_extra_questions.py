from django.db import migrations

EXTRA = [
    ("like-freier-abend", "Was machst du an einem freien Abend am liebsten?", "like"),
    ("dislike-ungeduld", "Was magst du nicht, wenn du müde bist?", "dislike"),
    ("like-geruch", "Welcher Geruch fühlt sich für dich nach Zuhause an?", "like"),
    ("dislike-kleine-dinge", "Welche kleine Sache im Alltag magst du gar nicht?", "dislike"),
    ("like-beruehrung", "Welche Berührung tut dir besonders gut?", "like"),
    ("dislike-druck", "Was magst du nicht, wenn es um Erwartungen geht?", "dislike"),
    ("like-musik", "Welche Musik hebt deine Stimmung?", "like"),
    ("dislike-gerauesche", "Welches Geräusch magst du überhaupt nicht?", "dislike"),
    ("like-ort", "An welchem Ort fühlst du dich besonders wohl?", "like"),
    ("dislike-verhalten", "Welches Verhalten magst du im Streit nicht?", "dislike"),
    ("like-zeit", "Wie verbringst du am liebsten Zeit zu zweit?", "like"),
    ("dislike-planung", "Was magst du nicht, wenn Pläne sich ändern?", "dislike"),
]


def seed(apps, schema_editor):
    PreferenceQuestion = apps.get_model("preferences", "PreferenceQuestion")
    for key, text, polarity in EXTRA:
        PreferenceQuestion.objects.update_or_create(
            key=key,
            defaults={"text": text, "polarity": polarity, "is_active": True, "clubroom": None},
        )


def unseed(apps, schema_editor):
    PreferenceQuestion = apps.get_model("preferences", "PreferenceQuestion")
    PreferenceQuestion.objects.filter(key__in=[key for key, _, _ in EXTRA]).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("preferences", "0003_preferencequestion_clubroom"),
    ]

    operations = [
        migrations.RunPython(seed, unseed),
    ]
