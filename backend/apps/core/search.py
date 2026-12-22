import re
import unicodedata
from dataclasses import dataclass, replace

from django.urls import NoReverseMatch, reverse

from apps.clubroom.permissions import GUEST, OWNER
from apps.core.navigation import RUBRICS, resolve_rubrics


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


def _rubric_features():
    features = []
    for rubric in RUBRICS:
        for destination in rubric.destinations:
            keywords = destination.keywords + (rubric.label.lower(),)
            features.append(
                Feature(
                    title=destination.label,
                    description=destination.description,
                    url_name=destination.url_name,
                    group=rubric.label,
                    keywords=keywords,
                    module=destination.module,
                    anchor=destination.anchor,
                    requires_owner=destination.requires_owner,
                    requires_non_guest=destination.requires_non_guest,
                    featured=destination.featured,
                )
            )
            for link in destination.links:
                link_keywords = link.keywords + (rubric.label.lower(), destination.label.lower())
                features.append(
                    Feature(
                        title=link.label,
                        description=link.description,
                        url_name=link.url_name,
                        group=rubric.label,
                        keywords=link_keywords,
                        module=link.module or destination.module,
                        anchor=link.anchor,
                        requires_owner=link.requires_owner,
                        requires_non_guest=link.requires_non_guest,
                    )
                )
    return features


EXTRA_FEATURES = (
    Feature(
        "ICS-Kalender-Abo",
        "Kalender-Abo für Thunderbird, Apple Kalender und Co. erzeugen oder erneuern.",
        "calendar:index",
        "Alltag",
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
        "Neuer Kalendereintrag",
        "Termin oder Aufgabe direkt im Kalender anlegen.",
        "calendar:index",
        "Alltag",
        ("termin", "aufgabe", "eintrag", "anlegen", "neu"),
        module="calendar",
        anchor="eintrag",
        requires_owner=True,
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
        "Neue Zeitkapsel",
        "Eine Zeitkapsel für einen späteren Zeitpunkt anlegen.",
        "capsules:create",
        "Nähe",
        ("zeitkapsel", "zeitkapseln", "neu", "anlegen", "versiegeln"),
        module="capsules",
        requires_owner=True,
    ),
    Feature(
        "Kapsel-Bedingungen",
        "Bedingungen für die Öffnung einer Zeitkapsel festlegen.",
        "capsules:condition_opt_in",
        "Nähe",
        ("bedingung", "bedingungen", "kapsel", "öffnen", "check-in"),
        module="capsules",
        requires_owner=True,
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
        "Neuer Wunsch",
        "Einen neuen Wunsch im geschützten Rahmen anlegen.",
        "wishes:create",
        "Gespräch",
        ("wunsch", "wünsche", "neu", "anlegen", "teilen"),
        module="wishes",
    ),
    Feature(
        "Meine Punkte",
        "Den eigenen Punktestand und Einlösungen ansehen.",
        "points:my",
        "Erinnern & Anerkennen",
        ("punkte", "mein", "stand", "einlösung"),
        module="points",
    ),
    Feature(
        "Mein Profil",
        "Persönliches Dyaden-Profil mit „Ich mag“, „Ich mag nicht“ und Kommunikationsbedürfnissen.",
        "profiles:me",
        "Konto",
        ("profil", "steckbrief", "ich mag", "ich mag nicht", "vorlieben", "partnerprofil"),
    ),
    Feature(
        "Startpunkt / Onboarding",
        "Profil und Lounge-Startdaten gemeinsam oder getrennt ausfüllen.",
        "profiles:onboarding",
        "Konto",
        ("onboarding", "startpunkt", "start", "einrichten", "willkommen", "profil"),
    ),
    Feature(
        "Profil von Partner:in",
        "Freigegebene Angaben des Gegenübers ansehen.",
        "profiles:partner",
        "Konto",
        ("partnerprofil", "partner", "profil", "gegenüber"),
    ),
    Feature(
        "Konto & Benachrichtigungen",
        "Eigenes Konto, Avatar und Benachrichtigungskanäle verwalten.",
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

FEATURES = tuple(_rubric_features()) + EXTRA_FEATURES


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


def with_rubric_copy(features: list[Feature]) -> list[Feature]:
    """Apply editable rubric titles to result groups without reordering cards."""

    resolved = resolve_rubrics(include_all=True)
    mapping = {raw.label: current.label for raw, current in zip(RUBRICS, resolved, strict=True)}
    return [
        replace(feature, group=mapping.get(feature.group, feature.group)) for feature in features
    ]
