import re
import unicodedata
from dataclasses import dataclass

from django.urls import NoReverseMatch, reverse

from apps.clubroom.permissions import GUEST, OWNER


@dataclass(frozen=True)
class Feature:
    title: str
    description: str
    url_name: str
    group: str
    keywords: tuple[str, ...] = ()
    module: str | None = None
    anchor: str = ""
    requires_owner: bool = False
    requires_non_guest: bool = False
    requires_membership: bool = False
    requires_no_membership: bool = False
    requires_staff: bool = False
    featured: bool = False

    @property
    def path(self) -> str:
        path = reverse(self.url_name)
        return f"{path}#{self.anchor}" if self.anchor else path


FEATURES = (
    Feature(
        "ICS-Kalender-Abo",
        "Kalender-Abo für Thunderbird, Apple Kalender und Co. erzeugen oder erneuern.",
        "calendar:index",
        "Kalender",
        (
            "ics",
            "ical",
            "webcal",
            "abo",
            "abonnieren",
            "feed",
            "export",
            "thunderbird",
            "apple",
            "google",
        ),
        module="calendar",
        anchor="abo",
        requires_owner=True,
        featured=True,
    ),
    Feature(
        "Kalender",
        "Termine, Aufgaben und gemeinsame Vorhaben in Tag, Woche, Monat und Agenda.",
        "calendar:index",
        "Kalender",
        ("termine", "monat", "woche", "agenda", "einträge", "aufgaben"),
        module="calendar",
        requires_owner=True,
        featured=True,
    ),
    Feature(
        "Neuer Kalendereintrag",
        "Termin oder Aufgabe direkt im Kalender anlegen.",
        "calendar:index",
        "Kalender",
        ("termin", "aufgabe", "eintrag", "anlegen", "neu"),
        module="calendar",
        anchor="eintrag",
        requires_owner=True,
    ),
    Feature(
        "Überraschungen",
        "Systemgesteuerte Türchen mit kleinen Impulsen für euch zwei.",
        "calendar:surprises",
        "Kalender",
        (
            "überraschungen",
            "ueberraschungen",
            "türchen",
            "adventskalender",
            "adventszeit",
            "impulse",
        ),
        module="calendar",
        requires_owner=True,
    ),
    Feature(
        "DateNight",
        "Eine gemeinsame Aktivität vorschlagen, bestätigen und im Kalender planen.",
        "datenight:index",
        "Nähe",
        ("datenight", "date", "aktivität", "pitch", "vorschlag", "kalender"),
        module="calendar",
        requires_owner=True,
        featured=True,
    ),
    Feature(
        "Lounge",
        "Der gemeinsame Alltag mit Stimmung, Check-in und nächstem Schritt.",
        "lounge:index",
        "Alltag",
        ("alltag", "stimmung", "checkin", "check-in", "startseite"),
        module="lounge",
        featured=True,
    ),
    Feature(
        "Stimmungsverlauf",
        "Die Stimmung im Clubraum über die Zeit ansehen.",
        "lounge:mood",
        "Alltag",
        ("stimmung", "verlauf", "barometer", "mood", "wochenrückblick"),
        module="lounge",
    ),
    Feature(
        "Check-in",
        "Die aktuelle Stimmung festhalten und den nächsten Schritt sehen.",
        "lounge:index",
        "Alltag",
        ("checkin", "check-in", "stimmung", "heute", "befinden"),
        module="lounge",
        anchor="checkin",
    ),
    Feature(
        "Wochenrückblick",
        "Die gemeinsame Woche reflektieren und festhalten.",
        "lounge:index",
        "Alltag",
        ("wochenrückblick", "woche", "review", "reflexion"),
        module="lounge",
        anchor="wochenrueckblick",
    ),
    Feature(
        "Chat",
        "Nachrichten, schnelle Grüße und den gemeinsamen Gesprächsfaden.",
        "messaging:index",
        "Alltag",
        ("nachrichten", "chat", "schreiben", "gespräch", "message"),
        module="messages",
        requires_owner=True,
    ),
    Feature(
        "Wünsche",
        "Wünsche teilen, Antworten geben und gemeinsame Vorstellungen sichtbar machen.",
        "wishes:index",
        "Nähe",
        ("wunsch", "wünsche", "concierge", "vorstellung", "teilen"),
        module="wishes",
        featured=True,
    ),
    Feature(
        "Neuer Wunsch",
        "Einen neuen Wunsch im geschützten Rahmen anlegen.",
        "wishes:create",
        "Nähe",
        ("wunsch", "wünsche", "neu", "anlegen", "teilen"),
        module="wishes",
    ),
    Feature(
        "Spielraum",
        "Challenges, gemeinsame Pläne und kleine Abenteuer.",
        "playbook:index",
        "Spiel",
        ("spielraum", "challenge", "abenteuer", "plan", "planen", "aktivität"),
        module="playbook",
    ),
    Feature(
        "Flüsterpost",
        "Kleine Missionen und leise Impulse für euch zwei.",
        "playbook:missions",
        "Spiel",
        ("flüsterpost", "fluesterpost", "mission", "missionen", "impulse"),
        module="playbook",
    ),
    Feature(
        "Séparée",
        "Fragen, Blind-Modus und Deals im geschützten Raum.",
        "roulette:index",
        "Nähe",
        ("separee", "séparée", "fragen", "blind", "blind-modus", "deal", "roulette"),
        module="roulette",
    ),
    Feature(
        "Zeitkapseln",
        "Nachrichten und Erinnerungen für später versiegeln.",
        "capsules:index",
        "Erinnerungen",
        ("zeitkapsel", "zeitkapseln", "kapsel", "versiegeln", "später", "zukunft"),
        module="capsules",
        requires_owner=True,
        featured=True,
    ),
    Feature(
        "Neue Zeitkapsel",
        "Eine Zeitkapsel für einen späteren Zeitpunkt anlegen.",
        "capsules:create",
        "Erinnerungen",
        ("zeitkapsel", "zeitkapseln", "neu", "anlegen", "versiegeln"),
        module="capsules",
        requires_owner=True,
    ),
    Feature(
        "Kapsel-Bedingungen",
        "Bedingungen für die Öffnung einer Zeitkapsel festlegen.",
        "capsules:condition_opt_in",
        "Erinnerungen",
        ("bedingung", "bedingungen", "kapsel", "öffnen", "check-in"),
        module="capsules",
        requires_owner=True,
    ),
    Feature(
        "Gemeinsamkeiten",
        "Freigegebene Antworten und Überschneidungen entdecken.",
        "vitrine:index",
        "Nähe",
        ("gemeinsamkeiten", "vitrine", "überschneidung", "antworten", "fragen"),
        module="vitrine",
    ),
    Feature(
        "Deep Talk",
        "Geführte Gespräche für mehr Tiefe und Verbindung.",
        "deep_talk:index",
        "Nähe",
        ("deep talk", "deeptalk", "gespräch", "tiefe", "protokoll", "fragen"),
        module="deep_talk",
    ),
    Feature(
        "Krisenmodus",
        "Einen geschützten Raum für schwierige Momente öffnen.",
        "crisis:index",
        "Sicherheit",
        ("krise", "krisenmodus", "schwierig", "schutz", "pause", "notfall"),
        module="lounge",
    ),
    Feature(
        "Vorlieben",
        "Eigene Vorlieben und Grenzen im geschützten Rahmen festhalten.",
        "preferences:index",
        "Nähe",
        ("vorlieben", "grenzen", "präferenzen", "neigungen", "profil"),
        module="preferences",
        requires_non_guest=True,
    ),
    Feature(
        "Danke sagen",
        "Danke-Einträge für dein Gegenüber formulieren; in der Lounge erscheint zufällig ein Danke.",
        "gratitude:index",
        "Nähe",
        ("danke", "dankbar", "wertschätzung", "anerkennung", "partner", "gratitude"),
        module="gratitude",
        requires_owner=True,
    ),
    Feature(
        "Punkte",
        "Gemeinsame Punkte, Anerkennung und kleine Belohnungen.",
        "points:index",
        "Alltag",
        ("punkte", "belohnung", "anerkennung", "einlösen", "reward"),
        module="points",
    ),
    Feature(
        "Meine Punkte",
        "Den eigenen Punktestand und Einlösungen ansehen.",
        "points:my",
        "Alltag",
        ("punkte", "mein", "stand", "einlösung"),
        module="points",
    ),
    Feature(
        "Galerie",
        "Gemeinsame Bilder und Erinnerungen in Alben sammeln.",
        "gallery:index",
        "Erinnerungen",
        ("galerie", "fotos", "bilder", "album", "erinnerungen"),
        module="gallery",
        requires_owner=True,
    ),
    Feature(
        "Momente",
        "Tägliche Fragen, gemeinsame Antworten und kleine Rituale.",
        "moments:index",
        "Erinnerungen",
        ("momente", "moment", "tägliche frage", "antwort", "ritual"),
        module="moments",
        requires_owner=True,
    ),
    Feature(
        "Gleichklang",
        "Eine gemeinsame Entscheidung oder einen Impuls miteinander abstimmen.",
        "moments:sync",
        "Erinnerungen",
        ("gleichklang", "sync", "abstimmen", "gemeinsam", "entscheidung"),
        module="moments",
        requires_owner=True,
    ),
    Feature(
        "Museum / Rückblick",
        "Erinnerungen und gemeinsame Wochen im Rückblick ansehen.",
        "moments:review",
        "Erinnerungen",
        ("museum", "rückblick", "rueckblick", "erinnerungen", "wochenrückblick"),
        module="moments",
        requires_owner=True,
    ),
    Feature(
        "Erkenntnisse",
        "Gemeinsame Muster, Stimmungen und Entwicklungen erkennen.",
        "insights:index",
        "Erinnerungen",
        ("erkenntnisse", "insights", "muster", "entwicklung", "stimmung"),
        module="insights",
        requires_owner=True,
    ),
    Feature(
        "Logbuch",
        "Die gemeinsame Geschichte und wichtige Ereignisse nachlesen.",
        "feed:index",
        "Erinnerungen",
        ("logbuch", "feed", "ereignisse", "verlauf", "geschichte"),
        module="feed",
    ),
    Feature(
        "Profil",
        "Eigenes Konto, Anzeigename, Avatar und Benachrichtigungskanäle.",
        "accounts:profile",
        "Konto",
        ("profil", "konto", "avatar", "anzeigename", "benachrichtigungen", "push"),
    ),
    Feature(
        "Datenexport",
        "Die eigenen Kontodaten als Export herunterladen.",
        "accounts:export",
        "Konto",
        ("export", "datenexport", "daten", "konto", "dsgvo"),
    ),
    Feature(
        "Konto löschen",
        "Das eigene Konto und die zugehörigen Daten löschen.",
        "accounts:delete",
        "Konto",
        ("löschen", "konto", "account", "daten", "dsgvo"),
    ),
    Feature(
        "Clubraum",
        "Mitglieder, Einladungen und den gemeinsamen Clubraum verwalten.",
        "clubroom:home",
        "Clubraum",
        ("clubraum", "mitglieder", "übersicht", "startseite"),
    ),
    Feature(
        "Clubraum-Einstellungen",
        "Name, Safeword, Regeln und die Rollen-Modul-Matrix bearbeiten.",
        "clubroom:settings",
        "Clubraum",
        (
            "einstellungen",
            "safeword",
            "safe word",
            "rollen",
            "rollenmatrix",
            "module",
            "rechte",
            "regeln",
        ),
        requires_owner=True,
        featured=True,
    ),
    Feature(
        "Mitglied einladen",
        "Eine Einladung mit Rolle per E-Mail versenden.",
        "clubroom:invite",
        "Clubraum",
        ("einladen", "einladung", "mitglied", "invite", "email", "rolle"),
        requires_owner=True,
    ),
    Feature(
        "Clubraum gründen",
        "Einen neuen geschützten Clubraum für euch anlegen.",
        "clubroom:create",
        "Clubraum",
        ("clubraum", "gründen", "neu", "anlegen", "starten"),
        requires_no_membership=True,
    ),
    Feature(
        "Verwaltung",
        "Plattform-Verwaltung, Inhalte und Break-Glass.",
        "admin_panel:dashboard",
        "Verwaltung",
        ("verwaltung", "management", "admin", "inhalte", "break glass"),
        requires_staff=True,
    ),
)


def normalize(value: str) -> str:
    value = value.lower().replace("ß", "ss")
    value = unicodedata.normalize("NFKD", value)
    value = "".join(char for char in value if not unicodedata.combining(char))
    return re.sub(r"[^a-z0-9]+", " ", value).strip()


def _is_visible(feature: Feature, user, membership) -> bool:
    if feature.requires_staff and not user.is_staff:
        return False
    if feature.requires_no_membership and membership is not None:
        return False
    if feature.module is not None and (
        membership is None or not membership.has_module_access(feature.module)
    ):
        return False
    if feature.requires_membership and membership is None:
        return False
    if feature.requires_owner and (membership is None or membership.role != OWNER):
        return False
    if feature.requires_non_guest and (membership is None or membership.role == GUEST):
        return False
    return True


def visible_features(user, membership) -> list[Feature]:
    features = []
    for feature in FEATURES:
        if not _is_visible(feature, user, membership):
            continue
        try:
            _ = feature.path
        except NoReverseMatch:
            continue
        features.append(feature)
    return features


def _score(feature: Feature, query: str) -> int | None:
    tokens = query.split()
    title = normalize(feature.title)
    description = normalize(feature.description)
    group = normalize(feature.group)
    keywords = normalize(" ".join(feature.keywords))
    haystack = " ".join((title, description, group, keywords))
    if not all(token in haystack for token in tokens):
        return None
    score = 0
    if query == title:
        score += 140
    elif title.startswith(query):
        score += 85
    elif query in title:
        score += 60
    if query in keywords:
        score += 45
    if query in description:
        score += 25
    for token in tokens:
        if token in title:
            score += 18
        elif token in keywords:
            score += 12
        elif token in group:
            score += 7
        elif token in description:
            score += 4
    return score


def search_features(features: list[Feature], query: str, limit: int = 8) -> list[Feature]:
    normalized = normalize(query)
    if not normalized:
        return []
    scored = [(score, feature) for feature in features if (score := _score(feature, normalized))]
    scored.sort(key=lambda item: (-item[0], item[1].title.casefold()))
    return [feature for _, feature in scored[:limit]]


def default_features(features: list[Feature], limit: int = 6) -> list[Feature]:
    featured = [feature for feature in features if feature.featured]
    return (featured or features)[:limit]
