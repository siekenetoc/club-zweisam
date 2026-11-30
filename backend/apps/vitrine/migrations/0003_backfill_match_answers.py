from django.db import migrations


def backfill(apps, schema_editor):
    Commonality = apps.get_model("vitrine", "Commonality")
    Match = apps.get_model("roulette", "Match")
    SecretAnswer = apps.get_model("roulette", "SecretAnswer")
    for commonality in Commonality.objects.filter(source_type="match"):
        match = Match.objects.filter(pk=commonality.source_id).first()
        if match is None:
            continue
        answers = {
            answer.user_id: answer.answer
            for answer in SecretAnswer.objects.filter(
                round_id=match.round_id, question_id=match.question_id
            )
        }
        commonality.answer_a = answers.get(match.user_a_id, "")
        commonality.answer_b = answers.get(match.user_b_id, "")
        commonality.save(update_fields=["answer_a", "answer_b"])


class Migration(migrations.Migration):
    dependencies = [
        ("vitrine", "0002_commonality_answer_a_commonality_answer_b"),
        ("roulette", "0004_extra_questions"),
    ]

    operations = [
        migrations.RunPython(backfill, migrations.RunPython.noop),
    ]
