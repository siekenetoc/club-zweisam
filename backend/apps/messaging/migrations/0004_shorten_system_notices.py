from django.db import migrations

REPLACEMENTS = {
    "Eine Gemeinsamkeit wurde freigegeben.": "Gemeinsamkeit freigegeben.",
    "Ein neuer Wunsch ist da.": "Neuer Wunsch.",
    "Ein Wunsch wurde geteilt.": "Wunsch geteilt.",
    "Ein Wunsch wurde beantwortet.": "Wunsch beantwortet.",
    "Eine Wunsch-Entscheidung ist da.": "Wunsch entschieden.",
    "Ein Wunsch wurde als erfüllt gemeldet.": "Wunsch erfüllt.",
    "Ein Wunsch wurde bestätigt.": "Wunsch bestätigt.",
    "Ein Séparée-Deal wurde angeboten.": "Deal angeboten.",
    "Ein Séparée-Deal wurde offenbart.": "Deal offenbart.",
    "Ein Séparée-Deal wurde abgelehnt.": "Deal abgelehnt.",
    "Ein Séparée-Deal ist abgelaufen.": "Deal abgelaufen.",
    "Ein Séparée-Deal wurde abgesagt.": "Deal abgesagt.",
    "Ein Séparée-Deal wurde beantwortet.": "Deal beantwortet.",
    "Eine Zeitkapsel wurde versiegelt.": "Zeitkapsel versiegelt.",
    "Eine Zeitkapsel ist bereit.": "Zeitkapsel bereit.",
    "Neue DateNight vorgeschlagen. Details im DateNight-Bereich.": "DateNight vorgeschlagen.",
    "Eine DateNight wurde vorgeschlagen.": "DateNight vorgeschlagen.",
    "DateNight bestätigt und im Kalender eingetragen.": "DateNight bestätigt.",
    "Eine DateNight wurde bestätigt.": "DateNight bestätigt.",
    "Eine DateNight wurde abgelehnt.": "DateNight abgelehnt.",
    "Eine DateNight wurde abgesagt.": "DateNight abgesagt.",
    "Ein geheimer Auftrag ist da.": "Auftrag eingegangen.",
    "Ein geheimer Auftrag wurde angenommen.": "Auftrag angenommen.",
    "Ein geheimer Auftrag wurde abgelehnt.": "Auftrag abgelehnt.",
    "Ein geheimer Auftrag wurde erledigt.": "Auftrag erledigt.",
    "Eine Challenge wurde gestartet.": "Challenge gestartet.",
    "Eine Challenge wurde abgeschlossen.": "Challenge geschafft.",
    "Eine Challenge wurde abgebrochen.": "Challenge abgebrochen.",
    "Eine Séparée-Runde wurde gestartet.": "Séparée-Runde gestartet.",
    "Eine Séparée-Runde wurde beendet.": "Séparée-Runde beendet.",
    "Eine Blind-Runde wurde gestartet.": "Blind-Runde gestartet.",
    "Eine Blind-Runde wurde gestartet. Antworten bleiben verborgen, bis beide geantwortet und getippt haben.": "Blind-Runde gestartet.",
    "In der Blind-Runde wurde geantwortet.": "Blind-Antwort eingegangen.",
    "In der Blind-Runde wurde eine Antwort abgegeben.": "Blind-Antwort eingegangen.",
    "In der Blind-Runde wurde eine Grenze gesetzt.": "Grenze gesetzt.",
    "Eine Grenze wurde gesetzt. Diese Frage wird nicht aufgelöst.": "Grenze gesetzt.",
    "In der Blind-Runde wurde ein Tipp abgegeben.": "Blind-Tipp abgegeben.",
    "Die Blind-Runde wurde aufgelöst.": "Blind-Runde aufgelöst.",
    "Die Blind-Runde ist aufgelöst. Öffnet Séparée für das Ergebnis.": "Blind-Runde aufgelöst.",
    "Ein Deep Talk wurde geplant.": "Deep Talk geplant.",
    "Ein Deep Talk wurde gestartet.": "Deep Talk gestartet.",
    "Ein Deep Talk wurde beendet.": "Deep Talk beendet.",
}


def shorten_system_notices(apps, schema_editor):
    Message = apps.get_model("messaging", "Message")
    for message in Message.objects.filter(kind="system").iterator():
        replacement = REPLACEMENTS.get(message.body)
        if replacement:
            message.body = replacement
            message.save(update_fields=["body"])


class Migration(migrations.Migration):
    dependencies = [
        ("messaging", "0003_message_links"),
    ]

    operations = [
        migrations.RunPython(shorten_system_notices, migrations.RunPython.noop),
    ]
