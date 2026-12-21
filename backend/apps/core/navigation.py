from dataclasses import dataclass, replace

from django.db.utils import OperationalError, ProgrammingError
from django.urls import NoReverseMatch, reverse

from apps.clubroom.permissions import GUEST, OWNER


@dataclass(frozen=True)
class NavLink:
    label: str
    description: str
    url_name: str
    anchor: str = ""
    module: str | None = None
    requires_owner: bool = False
    requires_non_guest: bool = False
    keywords: tuple[str, ...] = ()

    @property
    def path(self) -> str:
        try:
            base = reverse(self.url_name)
        except NoReverseMatch:
            return ""
        return f"{base}#{self.anchor}" if self.anchor else base


@dataclass(frozen=True)
class NavDestination:
    key: str
    label: str
    description: str
    url_name: str
    icon: str
    module: str
    requires_owner: bool = False
    requires_non_guest: bool = False
    links: tuple[NavLink, ...] = ()
    keywords: tuple[str, ...] = ()
    status_key: str = ""
    featured: bool = False
    anchor: str = ""

    @property
    def path(self) -> str:
        try:
            base = reverse(self.url_name)
        except NoReverseMatch:
            return ""
        return f"{base}#{self.anchor}" if self.anchor else base

    def visible_for(self, membership) -> bool:
        if membership is None:
            return False
        if not membership.has_module_access(self.module):
            return False
        if self.requires_owner and membership.role != OWNER:
            return False
        if self.requires_non_guest and membership.role == GUEST:
            return False
        return True


@dataclass(frozen=True)
class Rubric:
    slug: str
    label: str
    claim: str
    description: str
    destinations: tuple[NavDestination, ...]


@dataclass(frozen=True)
class ResolvedRubric:
    slug: str
    label: str
    claim: str
    description: str
    destinations: tuple[NavDestination, ...]


RUBRICS = (
    Rubric(
        slug="alltag",
        label="Alltag",
        claim="Was trägt uns im Alltag?",
        description=(
            "Alles, was euren gemeinsamen Alltag trägt – vom täglichen Check-in " "bis zur Chronik."
        ),
        destinations=(
            NavDestination(
                key="lounge",
                label="Lounge",
                description="Check-in, Stimmung und was heute ansteht.",
                url_name="lounge:index",
                icon="lounge",
                module="lounge",
                keywords=(
                    "alltag",
                    "stimmung",
                    "checkin",
                    "check-in",
                    "startseite",
                    "barometer",
                    "wochenrückblick",
                ),
                featured=True,
                links=(
                    NavLink(
                        label="Stimmungsverlauf",
                        description="Stimmung, Energie und Nähe über die Zeit ansehen.",
                        url_name="lounge:mood",
                        module="lounge",
                        keywords=("mood", "barometer", "verlauf"),
                    ),
                    NavLink(
                        label="Wochenrückblick",
                        description="Die gemeinsame Woche reflektieren und festhalten.",
                        url_name="lounge:index",
                        anchor="wochenrueckblick",
                        module="lounge",
                        keywords=("woche", "review", "reflexion"),
                    ),
                ),
            ),
            NavDestination(
                key="calendar",
                label="Kalender",
                description="Gemeinsame Termine, Aufgaben und Überraschungs-Türchen.",
                url_name="calendar:index",
                icon="calendar",
                module="calendar",
                requires_owner=True,
                keywords=(
                    "kalender",
                    "termine",
                    "aufgaben",
                    "überraschungen",
                    "ueberraschungen",
                    "adventskalender",
                    "türchen",
                    "advent",
                    "themenwoche",
                    "wochenende",
                ),
                links=(
                    NavLink(
                        label="Überraschungen",
                        description=(
                            "Systemgesteuerte Türchen: Wochenende, Themenwoche, " "Adventskalender."
                        ),
                        url_name="calendar:surprises",
                        module="calendar",
                        requires_owner=True,
                        keywords=(
                            "überraschungen",
                            "ueberraschungen",
                            "türchen",
                            "adventskalender",
                            "adventszeit",
                            "themenwoche",
                            "wochenende",
                            "advent",
                        ),
                    ),
                ),
            ),
            NavDestination(
                key="messages",
                label="Nachrichten",
                description="Euer geschützter Chat für Absprachen und Grüße.",
                url_name="messaging:index",
                icon="messages",
                module="messages",
                requires_owner=True,
                keywords=("nachrichten", "chat", "schreiben", "message", "grüße"),
                status_key="messages",
            ),
            NavDestination(
                key="feed",
                label="Logbuch",
                description="Die Chronik eurer Ereignisse – ohne Geheiminhalte.",
                url_name="feed:index",
                icon="feed",
                module="feed",
                keywords=("logbuch", "feed", "ereignisse", "verlauf", "geschichte", "chronik"),
            ),
        ),
    ),
    Rubric(
        slug="naehe",
        label="Nähe",
        claim="Was bringt uns einander näher?",
        description="Gemeinsame Zeit, Spiele und Gesten, die euch einander näher bringen.",
        destinations=(
            NavDestination(
                key="datenight",
                label="DateNight",
                description="Einen gemeinsamen Abend vorschlagen, bestätigen und im Kalender halten.",
                url_name="datenight:index",
                icon="datenight",
                module="calendar",
                requires_owner=True,
                keywords=(
                    "datenight",
                    "date",
                    "abend",
                    "aktivität",
                    "pitch",
                    "vorschlag",
                    "kalender",
                ),
                featured=True,
            ),
            NavDestination(
                key="playbook",
                label="Spielraum",
                description="Challenges und kleine Missionen für Nähe und Neugier.",
                url_name="playbook:index",
                icon="playbook",
                module="playbook",
                keywords=("spielraum", "challenge", "abenteuer", "plan", "flüsterpost", "mission"),
                links=(
                    NavLink(
                        label="Flüsterpost",
                        description="Kleine geheime Aufträge und leise Impulse für euch zwei.",
                        url_name="playbook:missions",
                        module="playbook",
                        keywords=("flüsterpost", "mission", "missionen", "auftrag"),
                    ),
                ),
            ),
            NavDestination(
                key="roulette",
                label="Séparée",
                description="Geheime Antworten, die erst nach beidseitiger Freigabe sichtbar werden.",
                url_name="roulette:index",
                icon="roulette",
                module="roulette",
                keywords=(
                    "separee",
                    "séparée",
                    "fragen",
                    "blind",
                    "blind-modus",
                    "deal",
                    "roulette",
                    "gemeinsamkeiten",
                ),
                links=(
                    NavLink(
                        label="Gemeinsamkeiten",
                        description="Freigegebene Matches und Antworten beider Seiten.",
                        url_name="vitrine:index",
                        module="vitrine",
                        keywords=("gemeinsamkeiten", "vitrine", "match", "überschneidung"),
                    ),
                ),
            ),
            NavDestination(
                key="capsules",
                label="Zeitkapseln",
                description="Briefe, Notizen oder Fragen, die auf einen späteren Moment warten.",
                url_name="capsules:index",
                icon="capsules",
                module="capsules",
                requires_owner=True,
                keywords=(
                    "zeitkapsel",
                    "zeitkapseln",
                    "kapsel",
                    "versiegeln",
                    "später",
                    "zukunft",
                    "brief",
                ),
                featured=True,
            ),
        ),
    ),
    Rubric(
        slug="gespraech",
        label="Gespräch",
        claim="Was müssen wir besprechen oder voneinander wissen?",
        description=(
            "Werkzeuge und Anlässe, um miteinander zu sprechen und einander " "besser zu verstehen."
        ),
        destinations=(
            NavDestination(
                key="deep_talk",
                label="Deep Talk",
                description="Ein Gespräch mit Agenda: starten, Themen durchgehen, Runde schließen.",
                url_name="deep_talk:index",
                icon="deep_talk",
                module="deep_talk",
                keywords=(
                    "deep talk",
                    "deeptalk",
                    "gespräch",
                    "agenda",
                    "leitfragen",
                    "protokoll",
                    "timeout",
                    "time-out",
                    "konflikt",
                    "reparatur",
                ),
                featured=True,
            ),
            NavDestination(
                key="wishes",
                label="Wünsche",
                description="Ein Anliegen stellen, beantwortet bekommen und gemeinsam bestätigen.",
                url_name="wishes:index",
                icon="wishes",
                module="wishes",
                keywords=("wunsch", "wünsche", "concierge", "vorstellung", "teilen", "anliegen"),
                featured=True,
            ),
            NavDestination(
                key="preferences",
                label="Vorlieben",
                description="Vorlieben und Grenzen kennenlernen – erst nach eurer Freigabe.",
                url_name="preferences:index",
                icon="preferences",
                module="preferences",
                requires_non_guest=True,
                keywords=("vorlieben", "grenzen", "präferenzen", "neigungen", "profil"),
            ),
            NavDestination(
                key="insights",
                label="Erkenntnisse",
                description="Gemeinsame Muster und Gedanken festhalten – als Gesprächsanlass.",
                url_name="insights:index",
                icon="insights",
                module="insights",
                requires_owner=True,
                keywords=("erkenntnisse", "insights", "muster", "entwicklung", "austausch"),
            ),
        ),
    ),
    Rubric(
        slug="erinnern",
        label="Erinnern & Anerkennen",
        claim="Was bleibt und was tut gut?",
        description="Momente, Bilder, Dank und Anerkennung – das, was bleibt und gut tut.",
        destinations=(
            NavDestination(
                key="moments",
                label="Momente",
                description="Tagesfrage, Gleichklang und gemeinsame Rituale.",
                url_name="moments:index",
                icon="moments",
                module="moments",
                requires_owner=True,
                keywords=(
                    "momente",
                    "moment",
                    "tägliche frage",
                    "antwort",
                    "ritual",
                    "gleichklang",
                ),
                links=(
                    NavLink(
                        label="Gleichklang",
                        description="Eine gemeinsame Entscheidung oder einen Impuls abstimmen.",
                        url_name="moments:sync",
                        module="moments",
                        requires_owner=True,
                        keywords=("gleichklang", "sync", "abstimmen", "entscheidung"),
                    ),
                    NavLink(
                        label="Museum / Rückblick",
                        description="Erinnerungen und gemeinsame Wochen im Rückblick ansehen.",
                        url_name="moments:review",
                        module="moments",
                        requires_owner=True,
                        keywords=("museum", "rückblick", "rueckblick", "erinnerungen"),
                    ),
                ),
            ),
            NavDestination(
                key="gallery",
                label="Galerie",
                description="Gemeinsame Bilder in geschützten Alben.",
                url_name="gallery:index",
                icon="gallery",
                module="gallery",
                requires_owner=True,
                keywords=("galerie", "fotos", "bilder", "album", "erinnerungen"),
            ),
            NavDestination(
                key="gratitude",
                label="Danke",
                description="Wertschätzung festhalten; ein Danke taucht in der Lounge auf.",
                url_name="gratitude:index",
                icon="gratitude",
                module="gratitude",
                requires_owner=True,
                keywords=("danke", "dankbar", "wertschätzung", "anerkennung", "gratitude"),
            ),
            NavDestination(
                key="points",
                label="Punkte",
                description="Anerkennung sichtbar machen und Belohnungen gemeinsam einlösen.",
                url_name="points:index",
                icon="points",
                module="points",
                keywords=("punkte", "belohnung", "anerkennung", "einlösen", "reward"),
            ),
        ),
    ),
)

RUBRIC_SLUGS = tuple(rubric.slug for rubric in RUBRICS)

NAMESPACE_TO_DESTINATION = {
    "lounge": "lounge",
    "calendar": "calendar",
    "messaging": "messages",
    "feed": "feed",
    "datenight": "datenight",
    "playbook": "playbook",
    "roulette": "roulette",
    "vitrine": "roulette",
    "capsules": "capsules",
    "deep_talk": "deep_talk",
    "wishes": "wishes",
    "preferences": "preferences",
    "insights": "insights",
    "moments": "moments",
    "gallery": "gallery",
    "gratitude": "gratitude",
    "points": "points",
}

SUBPAGE_LABELS = {
    ("lounge", "mood"): "Stimmungsverlauf",
    ("calendar", "surprises"): "Überraschungen",
    ("calendar", "surprise_open"): "Überraschungen",
    ("calendar", "surprise_skip"): "Überraschungen",
    ("calendar", "surprise_pause"): "Überraschungen",
    ("playbook", "missions"): "Flüsterpost",
    ("vitrine", "index"): "Gemeinsamkeiten",
    ("moments", "sync"): "Gleichklang",
    ("moments", "review"): "Museum / Rückblick",
}


def _link_visible(link: NavLink, membership, parent_module: str) -> bool:
    if membership is None:
        return False
    module = link.module or parent_module
    if not membership.has_module_access(module):
        return False
    if link.requires_owner and membership.role != OWNER:
        return False
    if link.requires_non_guest and membership.role == GUEST:
        return False
    return True


def _rubric_copy_overrides():
    try:
        from apps.pages.models import RubricCopy

        return {row.slug: row for row in RubricCopy.objects.all()}
    except (ImportError, OperationalError, ProgrammingError):
        return {}


def resolve_rubrics(membership=None, include_all=False, copy_overrides=None):
    """Return rubrics with copy overrides and permission-filtered destinations."""

    overrides = _rubric_copy_overrides() if copy_overrides is None else copy_overrides
    resolved = []
    for rubric in RUBRICS:
        destinations = []
        for destination in rubric.destinations:
            if not include_all and not destination.visible_for(membership):
                continue
            if include_all:
                links = destination.links
            else:
                links = tuple(
                    link
                    for link in destination.links
                    if _link_visible(link, membership, destination.module)
                )
            destinations.append(replace(destination, links=links))
        if not include_all and not destinations:
            continue
        override = overrides.get(rubric.slug)
        label = getattr(override, "title", "") or rubric.label
        claim = getattr(override, "claim", "") or rubric.claim
        description = getattr(override, "description", "") or rubric.description
        resolved.append(
            ResolvedRubric(
                slug=rubric.slug,
                label=label.strip(),
                claim=claim.strip(),
                description=description.strip(),
                destinations=tuple(destinations),
            )
        )
    return resolved


def all_destinations():
    for rubric in RUBRICS:
        for destination in rubric.destinations:
            yield rubric, destination


def destination_by_key(rubrics, key):
    for rubric in rubrics:
        for destination in rubric.destinations:
            if destination.key == key:
                return rubric, destination
    return None, None


def current_module_context(request, rubrics):
    match = getattr(request, "resolver_match", None)
    if match is None:
        return None
    key = NAMESPACE_TO_DESTINATION.get(match.namespace)
    if not key:
        return None
    rubric, destination = destination_by_key(rubrics, key)
    if destination is None:
        return None
    subpage = SUBPAGE_LABELS.get((match.namespace, match.url_name), "")
    parts = [rubric.label, destination.label]
    if subpage:
        parts.append(subpage)
    return {
        "rubric": rubric,
        "destination": destination,
        "subpage": subpage,
        "parts": parts,
    }


def active_destination_for_request(request, rubrics):
    context = current_module_context(request, rubrics)
    if context is None:
        return None, None
    return context["rubric"], context["destination"]


def status_hints(membership, user, rubrics):
    """Content-free contextual hints for the rubric panels."""

    if membership is None or membership.role != OWNER:
        return []
    if not membership.has_module_access("calendar"):
        return []
    try:
        from apps.calendar.surprises import openable_door_for

        door = openable_door_for(clubroom=membership.clubroom, user=user)
    except (OperationalError, ProgrammingError):
        door = None
    if door is None:
        return []
    _, destination = destination_by_key(rubrics, "calendar")
    if destination is None:
        return []
    return [
        {
            "rubric_slug": "alltag",
            "destination_key": "calendar",
            "label": "Ein Türchen wartet",
            "action": "Türchen öffnen",
            "url": reverse("calendar:surprises"),
            "status_key": "surprise",
        }
    ]


def navigation_payload(rubrics, hints=None):
    payload = []
    for rubric in rubrics:
        payload.append(
            {
                "slug": rubric.slug,
                "label": rubric.label,
                "claim": rubric.claim,
                "description": rubric.description,
                "destinations": [
                    {
                        "key": destination.key,
                        "label": destination.label,
                        "description": destination.description,
                        "url": destination.path,
                        "icon": destination.icon,
                        "status_key": destination.status_key,
                        "links": [
                            {
                                "label": link.label,
                                "description": link.description,
                                "url": link.path,
                            }
                            for link in destination.links
                            if link.path
                        ],
                    }
                    for destination in rubric.destinations
                    if destination.path
                ],
            }
        )
    return {"rubrics": payload, "hints": hints or []}
