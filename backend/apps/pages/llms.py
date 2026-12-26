from django.conf import settings as django_settings
from django.urls import reverse
from django.utils import timezone

from apps.core.navigation import resolve_rubrics
from apps.pages.models import LandingSettings
from apps.pages.seo import active_landing_faqs
from apps.pages.site import (
    OPERATOR_ADDRESS_LINE,
    OPERATOR_EMAIL,
    OPERATOR_NAME,
    OPERATOR_PHONE_DISPLAY,
    OPERATOR_PHONE_SCHEMA,
    SITE_NAME,
)


def _absolute(request, path):
    return request.build_absolute_uri(path)


def llms_txt_content(request):
    registration_enabled = getattr(django_settings, "REGISTRATION_ENABLED", True)
    landing = LandingSettings.load()
    faq_items = active_landing_faqs(registration_enabled)
    start_path = reverse("accounts:register") if registration_enabled else reverse("waitlist:index")
    start_label = "Kostenlos registrieren" if registration_enabled else "Interesse vormerken"

    lines = [
        f"# {SITE_NAME}",
        "",
        "> Club Zweisam ist ein geschützter Online-Raum für volljährige Paare. "
        "Er begleitet euch durch Alltag, Nähe und schwierige Gespräche – mit klaren "
        "Grenzen, Consent und auf Wunsch mit vertrauten Menschen oder professioneller Begleitung.",
        "",
        "## Kernfakten",
        "",
        f"- Anbieter: {OPERATOR_NAME}",
        f"- Anschrift: {OPERATOR_ADDRESS_LINE}, Deutschland",
        f"- Telefon: {OPERATOR_PHONE_DISPLAY} (international {OPERATOR_PHONE_SCHEMA})",
        f"- E-Mail: {OPERATOR_EMAIL}",
        "- Sprache: Deutsch",
        "- Zielgruppe: volljährige Paare; auf Wunsch mit vertrauten Dritten, Beratung oder Mediation",
        "- Angebot: Online-Portal, deutschlandweit nutzbar",
        "- Kein Therapieersatz und kein Notdienst. Bei akuter Gefahr: Notruf 112 oder Polizei 110.",
        "- Datenschutz: Inhalte werden verschlüsselt gespeichert, nicht für Werbung genutzt "
        "und nicht weitergegeben. Reichweitenmessung mit Matomo ohne Cookies; keine Werbe-Cookies.",
        f"- Start: {start_label} unter {_absolute(request, start_path)}",
        "",
        "## Funktionen",
        "",
    ]
    for rubric in resolve_rubrics(include_all=True):
        lines.append(f"### {rubric.label}")
        if rubric.description:
            lines.append(rubric.description)
        lines.append("")
        for destination in rubric.destinations:
            lines.append(f"- {destination.label}: {destination.description}")
        lines.append("")

    if faq_items:
        lines.extend(["## Häufige Fragen", ""])
        for item in faq_items:
            lines.extend([f"### {item['question']}", "", item["answer"], ""])

    page_slugs = (
        ("Startseite", "/"),
        ("Impressum", reverse("pages:detail", kwargs={"slug": "impressum"})),
        ("Datenschutzerklärung", reverse("pages:detail", kwargs={"slug": "datenschutz"})),
        ("Nutzungsbedingungen (AGB)", reverse("pages:detail", kwargs={"slug": "agb"})),
        ("Partner und Hilfe", reverse("pages:detail", kwargs={"slug": "partner"})),
        ("Disclaimer", reverse("pages:detail", kwargs={"slug": "disclaimer"})),
        (start_label, start_path),
        ("Sitemap", "/sitemap.xml"),
    )
    lines.extend(["## Seiten", ""])
    for label, path in page_slugs:
        lines.append(f"- [{label}]({_absolute(request, path)})")

    lines.extend(
        [
            "",
            "Beschreibung der Startseite: "
            + (
                landing.seo_description
                or "Geschützter Online-Raum für Paare mit Consent und optionaler Begleitung."
            ),
            f"Stand: {timezone.localdate().isoformat()}",
            "",
        ]
    )
    return "\n".join(lines)
