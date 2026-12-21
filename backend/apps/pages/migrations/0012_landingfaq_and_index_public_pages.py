from django.db import migrations, models

FAQ_ITEMS = [
    (
        "Ist Club Zweisam eine Paartherapie?",
        "Nein. Club Zweisam ist ein geschützter Beziehungsraum und ersetzt keine Therapie.",
        "",
        1,
    ),
    (
        "Wer kann teilnehmen?",
        "Zwei Hauptmitglieder und auf Wunsch vertraute Menschen, denen ihr Zugang gebt.",
        "",
        2,
    ),
    (
        "Bleiben unsere Inhalte privat?",
        "Eure Inhalte werden verschlüsselt gespeichert, nicht für Werbung genutzt und nicht weitergegeben.",
        "",
        3,
    ),
    (
        "Wie starten wir?",
        "Registrieren, Clubraum gründen und anschließend vertraute Menschen einladen.",
        "Auf die Warteliste setzen, zum Start informiert werden und anschließend euren Clubraum gründen.",
        4,
    ),
]

INDEXABLE_SLUGS = ("agb", "impressum", "datenschutz", "partner", "disclaimer")


def seed_faq_and_index_pages(apps, schema_editor):
    LandingFaq = apps.get_model("pages", "LandingFaq")
    StaticPage = apps.get_model("pages", "StaticPage")

    for question, answer, answer_waitlist, order in FAQ_ITEMS:
        LandingFaq.objects.get_or_create(
            question=question,
            defaults={
                "answer": answer,
                "answer_waitlist": answer_waitlist,
                "order": order,
                "is_active": True,
            },
        )

    StaticPage.objects.filter(slug__in=INDEXABLE_SLUGS).update(is_seo_indexable=True)


class Migration(migrations.Migration):

    dependencies = [
        ("pages", "0011_seed_rubric_copy"),
    ]

    operations = [
        migrations.CreateModel(
            name="LandingFaq",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
                    ),
                ),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("question", models.CharField(max_length=200)),
                ("answer", models.TextField()),
                ("answer_waitlist", models.TextField(blank=True)),
                ("order", models.PositiveIntegerField(default=0)),
                ("is_active", models.BooleanField(default=True)),
            ],
            options={
                "verbose_name": "Landing-FAQ",
                "verbose_name_plural": "Landing-FAQs",
                "ordering": ["order", "id"],
            },
        ),
        migrations.RunPython(seed_faq_and_index_pages, migrations.RunPython.noop),
    ]
