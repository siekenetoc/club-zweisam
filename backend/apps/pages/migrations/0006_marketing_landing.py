from django.db import migrations

SECTIONS = [
    (
        "Mehr als ein Chat",
        "<p>Alltag, Nähe und schwierige Gespräche an einem Ort – ohne dass eure Beziehung zwischen allen anderen Nachrichten verschwindet.</p>",
        1,
    ),
    (
        "Consent ist Teil des Designs",
        "<p>Safeword, Grenzen und beidseitige Zustimmung sind keine Extras. Jede Person kann jederzeit pausieren oder abbrechen.</p>",
        2,
    ),
    (
        "Auf Wunsch mit Begleitung",
        "<p>Mediatoren, Berater oder vertraute Menschen können einbezogen werden. Ihr entscheidet, wer dabei ist und was geteilt wird.</p>",
        3,
    ),
    (
        "Diskretion, die bleibt",
        "<p>Eure Inhalte werden verschlüsselt gespeichert, nicht für Werbung genutzt und nicht weitergegeben.</p>",
        4,
    ),
]


def marketing_landing(apps, schema_editor):
    LandingSettings = apps.get_model("pages", "LandingSettings")
    LandingSection = apps.get_model("pages", "LandingSection")

    settings = LandingSettings.objects.get_or_create(pk=1)[0]
    settings.hero_kicker = "Beziehung · Nähe · Klarheit"
    settings.hero_title = "Ein geschützter Raum für eure Beziehung."
    settings.hero_text = (
        "Club Zweisam begleitet euch durch Alltag, Nähe und schwierige Gespräche – "
        "mit klaren Grenzen, Consent und auf Wunsch mit vertrauten Menschen an eurer Seite."
    )
    settings.primary_cta_label = "Kostenlos registrieren"
    settings.primary_cta_url = "/registrieren/"
    settings.secondary_cta_label = "Anmelden"
    settings.secondary_cta_url = "/anmelden/"
    settings.seo_title = "Club Zweisam – Geschützter Raum für eure Beziehung"
    settings.seo_description = (
        "Club Zweisam begleitet Paare durch Alltag, Nähe und schwierige Gespräche – "
        "mit Consent, Diskretion und optionaler Begleitung."
    )
    settings.og_image = "brand/og-default.png"
    settings.save()

    LandingSection.objects.update(is_active=False)
    for title, body, order in SECTIONS:
        LandingSection.objects.update_or_create(
            title=title,
            defaults={
                "body_html": body,
                "order": order,
                "is_active": True,
            },
        )


class Migration(migrations.Migration):
    dependencies = [
        ("pages", "0005_landingsettings_og_image_and_more"),
    ]

    operations = [
        migrations.RunPython(marketing_landing, migrations.RunPython.noop),
    ]
