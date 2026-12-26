from django.db import migrations

MATOMO_SECTION = """<h2>7. Reichweitenmessung mit Matomo</h2>
<p>Zur bedarfsgerechten Gestaltung und Reichweitenmessung unseres Angebots setzen wir Matomo ein, eine quelloffene Analysesoftware, die von der SIEKE-NET GmbH selbst betrieben wird (analytics.sieke-net.com, Website-ID 72). Matomo verarbeitet dazu die aufgerufene Seite, die Herkunftsseite (Referrer), Zeitpunkt, Browser- und Geräteinformationen sowie die IP-Adresse. Die Auswertung erfolgt ohne Cookies und ohne geräteübergreifende Profile; Matomo wird ohne Werbe- oder Profilingfunktionen eingesetzt. Rechtsgrundlage ist unser berechtigtes Interesse an der sicheren und bedarfsgerechten Gestaltung und Reichweitenmessung (Art. 6 Abs. 1 lit. f DSGVO).</p>
<p>Wenn dein Browser „Do Not Track“ sendet, wird die Messung nicht ausgelöst. Du kannst der Verarbeitung außerdem jederzeit mit Wirkung für die Zukunft per E-Mail an <a href="mailto:info@sieke-net.com">info@sieke-net.com</a> widersprechen. Weitere Informationen zu deinen Rechten findest du in Abschnitt 10.</p>

<h2>8. Keine Werbung, kein Verkauf</h2>
<p>Wir verkaufen keine personenbezogenen Daten und nutzen sie nicht für Werbeprofile. Technisch notwendige Cookies und lokale Speicher dienen der Anmeldung, Sicherheit und Funktionsfähigkeit; die Matomo-Reichweitenmessung erfolgt ohne Cookies (siehe Abschnitt 7).</p>"""

OLD_PRIVACY_SECTION = """<h2>7. Keine Werbung, kein Verkauf</h2>
<p>Wir verkaufen keine personenbezogenen Daten und nutzen sie nicht für Werbeprofile. Club Zweisam setzt keine Tracking-Cookies zur Reichweitenmessung ein. Technisch notwendige Cookies und lokale Speicher dienen der Anmeldung, Sicherheit und Funktionsfähigkeit.</p>"""

WIDERRUF_SECTION = """<h2>14. Widerrufsrecht für Verbraucher</h2>
<p>Verbraucherinnen und Verbraucher haben bei kostenpflichtigen Verträgen über die Nutzung von Club Zweisam ein gesetzliches Widerrufsrecht. Die Widerrufsfrist beträgt 14 Tage ab dem Tag des Vertragsschlusses. Um das Widerrufsrecht auszuüben, genügt eine eindeutige Erklärung (z. B. per Brief oder E-Mail) an: SIEKE-NET GmbH, Ramlinger Str. 43A, 31303 Burgdorf OT Ehlershausen, E-Mail: <a href="mailto:info@sieke-net.com">info@sieke-net.com</a>.</p>
<p>Die Rücksendung eines Muster-Widerrufsformulars ist nicht vorgeschrieben. Wir bestätigen den Eingang des Widerrufs unverzüglich. Bereits geleistete Zahlungen erstatten wir unverzüglich und spätestens binnen 14 Tagen ab Eingang des Widerrufs auf demselben Zahlungsweg, den du bei der ursprünglichen Zahlung verwendet hast, sofern nichts anderes vereinbart wurde.</p>
<p>Bei Dienstleistungen erlischt das Widerrufsrecht, wenn wir die Leistung vollständig erbracht haben und du vor Beginn der Ausführung ausdrücklich zugestimmt und deine Kenntnis vom Erlöschen des Widerrufsrechts bestätigt hast (§ 356 Abs. 4 BGB). Bei digitalen Inhalten gilt die entsprechende Regelung des § 356 Abs. 5 BGB. Gesetzliche Ausnahmen vom Widerrufsrecht, insbesondere nach § 312g Abs. 2 BGB, bleiben unberührt.</p>
<p>Das jederzeitige Recht, dein Konto über die Profileinstellungen zu löschen, bleibt von diesem Widerrufsrecht unabhängig bestehen.</p>

<h2>15. Kontakt</h2>"""


def update_legal_pages(apps, schema_editor):
    StaticPage = apps.get_model("pages", "StaticPage")

    privacy = StaticPage.objects.filter(slug="datenschutz").first()
    if privacy is not None and OLD_PRIVACY_SECTION in privacy.content_html:
        content = privacy.content_html.replace(OLD_PRIVACY_SECTION, MATOMO_SECTION)
        content = content.replace("<h2>8. Speicherdauer</h2>", "<h2>9. Speicherdauer</h2>")
        content = content.replace("<h2>9. Eure Rechte</h2>", "<h2>10. Eure Rechte</h2>")
        content = content.replace(
            "<h2>10. Minderjährige und Notfälle</h2>",
            "<h2>11. Minderjährige und Notfälle</h2>",
        )
        privacy.content_html = content
        privacy.save(update_fields=["content_html"])

    agb = StaticPage.objects.filter(slug="agb").first()
    if agb is not None and "<h2>14. Kontakt</h2>" in agb.content_html:
        agb.content_html = agb.content_html.replace("<h2>14. Kontakt</h2>", WIDERRUF_SECTION)
        agb.save(update_fields=["content_html"])


class Migration(migrations.Migration):
    dependencies = [
        ("pages", "0013_alter_landingsettings_primary_cta_url"),
    ]

    operations = [
        migrations.RunPython(update_legal_pages, migrations.RunPython.noop),
    ]
