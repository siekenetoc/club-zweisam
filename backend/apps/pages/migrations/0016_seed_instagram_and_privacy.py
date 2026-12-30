from django.db import migrations

INSTAGRAM_PRIVACY_SECTION = """
<h2>12. Instagram-Beiträge auf der Startseite</h2>
<p>Wenn wir auf unserer Startseite die letzten drei Beiträge unseres Instagram-Kontos anzeigen, rufen wir die Beiträge und Vorschaubilder über die offizielle Instagram-API (Meta Platforms Ireland Limited) serverseitig ab und speichern die Vorschaubilder auf unserem Server. Dabei werden keine Daten der Besucher:innen an Instagram oder Meta übermittelt; Instagram-Skripte, iFrames oder Cookies werden auf der Startseite nicht eingesetzt.</p>
<p>Die Verarbeitung erfolgt zur Darstellung unserer Inhalte auf der Website auf Grundlage unseres berechtigten Interesses (Art. 6 Abs. 1 lit. f DSGVO). Erst wenn du einen Beitrag oder unser Profil auf Instagram öffnest, gelten die Bedingungen und Datenschutzhinweise von Instagram/Meta. Gespeicherte Vorschaubilder werden entfernt, sobald ein Beitrag nicht mehr zu den drei aktuellen Beiträgen gehört.</p>
""".strip()


def seed_instagram(apps, schema_editor):
    InstagramConnection = apps.get_model("pages", "InstagramConnection")
    InstagramConnection.objects.get_or_create(pk=1)

    StaticPage = apps.get_model("pages", "StaticPage")
    privacy = StaticPage.objects.filter(slug="datenschutz").first()
    if privacy is None or "Instagram-Beiträge auf der Startseite" in privacy.content_html:
        return
    privacy.content_html = f"{privacy.content_html.rstrip()}\n{INSTAGRAM_PRIVACY_SECTION}"
    privacy.save(update_fields=["content_html"])


class Migration(migrations.Migration):
    dependencies = [
        ("pages", "0015_instagramconnection_instagrampost_and_more"),
    ]

    operations = [
        migrations.RunPython(seed_instagram, migrations.RunPython.noop),
    ]
