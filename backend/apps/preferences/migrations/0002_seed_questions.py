from django.db import migrations

QUESTIONS = (
    ("like-alltag", "Was magst du an einem ganz normalen Tag besonders?", "like"),
    ("dislike-no-go", "Was magst du auf keinen Fall?", "dislike"),
    ("like-kleine-freude", "Womit machst du dir eine kleine Freude?", "like"),
    ("dislike-nach-langem-tag", "Was magst du nach einem langen Tag gar nicht?", "dislike"),
    ("like-ritual", "Welches kleine Ritual magst du?", "like"),
    ("dislike-ueberraschung", "Was magst du bei Überraschungen nicht?", "dislike"),
    ("like-essen", "Was isst du besonders gern?", "like"),
    ("dislike-zeit-zu-zweit", "Was magst du in eurer Zeit zu zweit auf keinen Fall?", "dislike"),
    ("like-zaertlichkeit", "Wie magst du Zärtlichkeit am liebsten?", "like"),
    ("dislike-streit", "Was magst du im Streit auf keinen Fall?", "dislike"),
    ("like-wochenende", "Was gehört für dich zu einem guten Wochenende?", "like"),
    ("dislike-alltag", "Was magst du im Alltag überhaupt nicht?", "dislike"),
)


def seed(apps, schema_editor):
    PreferenceQuestion = apps.get_model("preferences", "PreferenceQuestion")
    for key, text, polarity in QUESTIONS:
        PreferenceQuestion.objects.update_or_create(
            key=key,
            defaults={"text": text, "polarity": polarity, "is_active": True},
        )


def unseed(apps, schema_editor):
    PreferenceQuestion = apps.get_model("preferences", "PreferenceQuestion")
    PreferenceQuestion.objects.filter(key__in=[item[0] for item in QUESTIONS]).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("preferences", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(seed, unseed),
    ]
