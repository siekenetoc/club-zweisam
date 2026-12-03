from django.db import migrations

WAITLIST_SECTION = """
<h2>Warteliste und Launch-Informationen</h2>
<p>Wenn du dich für die Warteliste einträgst, verarbeiten wir deine E-Mail-Adresse, deinen Namen, deine freiwillige Nachricht sowie den Zeitpunkt und die technischen Nachweise deiner Einwilligung (IP-Adresse und Browser-Kennung), um dich einmalig über die Freischaltung von Club Zweisam zu informieren. Rechtsgrundlage ist deine Einwilligung nach Art. 6 Abs. 1 lit. a DSGVO.</p>
<p>Wir verwenden das Double-Opt-in-Verfahren: Erst nach deiner ausdrücklichen Bestätigung nehmen wir dich in die Warteliste auf. Du kannst deine Einwilligung jederzeit über den Abmeldelink in der E-Mail oder über die Wartelistenseite widerrufen. Die interne Benachrichtigung über eine bestätigte Anmeldung geht an info@club-zweisam.de.</p>
<p>Unbestätigte Wartelisten-Einträge löschen wir nach 30 Tagen. Bestätigte Einträge bleiben bis zur Abmeldung oder bis zur manuellen Löschung gespeichert. Weitere Informationen zu deinen Rechten findest du in dieser Datenschutzerklärung.</p>
""".strip()


def add_waitlist_privacy(apps, schema_editor):
    StaticPage = apps.get_model("pages", "StaticPage")
    page = StaticPage.objects.filter(slug="datenschutz").first()
    if page is None or "Warteliste und Launch-Informationen" in page.content_html:
        return
    page.content_html = f"{page.content_html.rstrip()}\n{WAITLIST_SECTION}"
    page.save(update_fields=["content_html"])


class Migration(migrations.Migration):
    dependencies = [
        ("pages", "0008_remove_duplicate_stand"),
    ]

    operations = [
        migrations.RunPython(add_waitlist_privacy, migrations.RunPython.noop),
    ]
