from django.db import migrations, models

EVENT_CHOICES = [
    ("clubroom.created", "Clubraum gegründet"),
    ("member.joined", "Mitglied beigetreten"),
    ("member.removed", "Mitglied entfernt"),
    ("wish.created", "Wunsch gestellt"),
    ("wish.shared", "Wunsch geteilt"),
    ("wish.decided", "Wunsch-Entscheidung"),
    ("wish.responded", "Wunsch beantwortet"),
    ("wish.fulfilled", "Wunsch erfüllt gemeldet"),
    ("wish.confirmed", "Wunsch bestätigt"),
    ("match.released", "Match freigegeben"),
    ("roulette.round.started", "Séparée-Runde gestartet"),
    ("roulette.blind.started", "Blind-Runde gestartet"),
    ("roulette.blind.answer", "Blind-Antwort abgegeben"),
    ("roulette.blind.boundary", "Blind-Grenze gesetzt"),
    ("roulette.blind.guess", "Blind-Tipp abgegeben"),
    ("roulette.blind.revealed", "Blind-Runde aufgelöst"),
    ("roulette.round.ended", "Séparée-Runde beendet"),
    ("challenge.started", "Challenge gestartet"),
    ("challenge.completed", "Challenge abgeschlossen"),
    ("challenge.aborted", "Challenge abgebrochen"),
    ("checkin.created", "Check-in"),
    ("message.created", "Nachricht"),
    ("datenight.proposed", "DateNight vorgeschlagen"),
    ("capsule.sealed", "Zeitkapsel versiegelt"),
    ("capsule.ready", "Zeitkapsel bereit"),
    ("capsule.opened", "Zeitkapsel geöffnet"),
    ("capsule.revoked", "Zeitkapsel widerrufen"),
    ("roulette.deal.proposed", "Séparée-Deal angeboten"),
    ("mission.proposed", "Geheimer Auftrag angelegt"),
    ("mission.accepted", "Geheimer Auftrag angenommen"),
    ("mission.declined", "Geheimer Auftrag abgelehnt"),
    ("mission.completed", "Geheimer Auftrag erledigt"),
    ("roulette.deal.revealed", "Séparée-Deal offenbart"),
    ("roulette.deal.declined", "Séparée-Deal abgelehnt"),
    ("roulette.deal.expired", "Séparée-Deal abgelaufen"),
    ("roulette.deal.cancelled", "Séparée-Deal abgesagt"),
    ("datenight.accepted", "DateNight bestätigt"),
    ("datenight.declined", "DateNight abgelehnt"),
    ("datenight.cancelled", "DateNight abgesagt"),
    ("break_glass.access", "Admin-Zugriff protokolliert"),
    ("talk.invited", "Deep Talk geplant"),
    ("talk.accepted", "Deep Talk angenommen"),
    ("talk.declined", "Deep Talk abgelehnt"),
    ("talk.cancelled", "Deep Talk abgesagt"),
    ("talk.started", "Deep Talk gestartet"),
    ("talk.ended", "Deep Talk beendet"),
    ("surprise.ready", "Überraschung wartet"),
    ("profile.completed", "Profil abgeschlossen"),
    ("profile.reminder", "Erinnerung an den Startpunkt"),
]


class Migration(migrations.Migration):

    dependencies = [
        ("feed", "0016_alter_feedevent_event_type_and_more"),
    ]

    operations = [
        migrations.AlterField(
            model_name="feedevent",
            name="event_type",
            field=models.CharField(choices=EVENT_CHOICES, max_length=48),
        ),
        migrations.AlterField(
            model_name="notification",
            name="event_type",
            field=models.CharField(choices=EVENT_CHOICES, max_length=48),
        ),
        migrations.AlterField(
            model_name="notificationpreference",
            name="event_type",
            field=models.CharField(choices=EVENT_CHOICES, max_length=48),
        ),
    ]
