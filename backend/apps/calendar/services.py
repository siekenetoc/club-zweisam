from datetime import timedelta

from django.utils import timezone

from apps.calendar.models import KIND_EVENT, CalendarEntry


def next_pitch(clubroom, now=None):
    now = now or timezone.now()
    return (
        CalendarEntry.objects.filter(
            clubroom=clubroom,
            kind=KIND_EVENT,
            is_done=False,
            start_at__gte=now,
        )
        .select_related("created_by")
        .order_by("start_at")
        .first()
    )


def countdown_for(target, now=None):
    now = now or timezone.now()
    delta = target - now
    total_minutes = max(0, int(delta.total_seconds() // 60))
    return {
        "days": total_minutes // (24 * 60),
        "hours": (total_minutes % (24 * 60)) // 60,
        "minutes": total_minutes % 60,
        "is_today": target.date() == now.date(),
        "is_past": delta.total_seconds() <= 0,
    }


def upcoming_pitches(clubroom, days=7, now=None):
    now = now or timezone.now()
    return CalendarEntry.objects.filter(
        clubroom=clubroom,
        kind=KIND_EVENT,
        is_done=False,
        start_at__gte=now,
        start_at__lte=now + timedelta(days=days),
    ).order_by("start_at")


ADVENT_IDEAS = [
    ("Ein leiser Anfang", "Sagt euch heute einen Satz, der euch gut tut."),
    ("Drei Dinge", "Nennt drei Dinge, die ihr heute aneinander bemerkt habt."),
    ("Eine kleine Pause", "Macht gemeinsam zwei Minuten Pause – ohne Bildschirm."),
    ("Ein Foto", "Schießt ein Bild von etwas, das euren Tag beschreibt."),
    ("Eine Frage", "Was hast du heute gebraucht, ohne es zu sagen?"),
    ("Ein Dank", "Dankt euch für etwas Kleines."),
    ("Ein Lied", "Teilt einen Song, der euch gerade begleitet."),
    ("Ein Ort", "Erinnert euch an einen Ort, der euch beiden gehört."),
    ("Eine Berührung", "Fragt, welche Berührung sich heute gut anfühlt."),
    ("Ein Wunsch", "Flüstert einen kleinen Wunsch für die Woche."),
    ("Ein Kompliment", "Sagt etwas, das ihr am anderen schätzt."),
    ("Ein gemeinsames Nein", "Worauf könnt ihr heute gemeinsam verzichten?"),
    ("Eine Erinnerung", "Was war euer schönster Moment in diesem Jahr?"),
    ("Ein gemeinsames Ja", "Was wollt ihr diese Woche ausprobieren?"),
    ("Ein stiller Moment", "Sitzt eine Minute nebeneinander, ohne etwas zu sagen."),
    ("Eine kleine Geste", "Macht einander eine unerwartete kleine Freude."),
    ("Ein Geheimnis", "Teilt etwas, das ihr noch nicht oft erzählt habt."),
    ("Ein gemeinsames Lachen", "Erzählt euch den schlechtesten Witz, den ihr kennt."),
    ("Eine Grenze", "Benennt eine kleine Grenze, die euch wichtig ist."),
    ("Ein gemeinsames Bild", "Was würdet ihr heute zeichnen, wenn ihr könntet?"),
    ("Ein später Gedanke", "Was möchtet ihr dem anderen noch sagen?"),
    ("Ein Anfang", "Welchen kleinen Anfang wollt ihr heute machen?"),
    ("Ein gemeinsames Dankeschön", "Dankt euch für das, was diese Zeit möglich gemacht hat."),
    ("Ein letztes Licht", "Lasst den Abend mit einem gemeinsamen Ritual ausklingen."),
]


def create_advent_calendar(*, clubroom, user, title: str, start_date, length: int):
    from apps.calendar.models import AdventCalendar, AdventDoor
    from apps.clubroom.models import Membership
    from apps.clubroom.permissions import OWNER

    membership = Membership.objects.filter(
        clubroom=clubroom, user=user, revoked_at__isnull=True, role=OWNER
    ).first()
    if membership is None or not membership.has_module_access("calendar"):
        raise ValueError("Kein Zugriff auf den Adventskalender.")
    if length not in {7, 24}:
        raise ValueError("Der Kalender braucht 7 oder 24 Türchen.")
    calendar = AdventCalendar.objects.create(
        clubroom=clubroom,
        title=title.strip(),
        start_date=start_date,
        length=length,
        created_by=user,
    )
    for day in range(1, length + 1):
        title_text, content = ADVENT_IDEAS[(day - 1) % len(ADVENT_IDEAS)]
        AdventDoor.objects.create(
            calendar=calendar,
            day=day,
            title=title_text,
            content=content,
        )
    return calendar
