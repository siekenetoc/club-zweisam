import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("roulette", "0006_round_mode_answerguess_blindmodeoptin_blindreveal"),
    ]

    operations = [
        migrations.AddField(
            model_name="question",
            name="is_active",
            field=models.BooleanField(default=True),
        ),
        migrations.CreateModel(
            name="RoundQuestion",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
                    ),
                ),
                ("order", models.PositiveSmallIntegerField()),
                (
                    "question",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="round_links",
                        to="roulette.question",
                    ),
                ),
                (
                    "round",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="question_links",
                        to="roulette.round",
                    ),
                ),
            ],
            options={
                "verbose_name": "Rundenfrage",
                "verbose_name_plural": "Rundenfragen",
                "ordering": ["order"],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("round", "question"), name="unique_round_question"
                    ),
                    models.UniqueConstraint(
                        fields=("round", "order"), name="unique_round_question_order"
                    ),
                ],
            },
        ),
    ]
