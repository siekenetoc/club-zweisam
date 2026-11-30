import json
from html import unescape

from django.templatetags.static import static
from django.utils.html import strip_tags

from apps.pages.models import LandingSettings

FAQ = (
    (
        "Ist Club Zweisam eine Paartherapie?",
        "Nein. Club Zweisam ist ein geschützter Beziehungsraum und ersetzt keine Therapie.",
    ),
    (
        "Wer kann teilnehmen?",
        "Zwei Hauptmitglieder und auf Wunsch vertraute Menschen, denen ihr Zugang gebt.",
    ),
    (
        "Bleiben unsere Inhalte privat?",
        "Eure Inhalte werden verschlüsselt gespeichert, nicht für Werbung genutzt und nicht weitergegeben.",
    ),
    (
        "Wie starten wir?",
        "Registrieren, Clubraum gründen und anschließend vertraute Menschen einladen.",
    ),
)


def _absolute_image(request, value):
    path = value or "brand/og-default.png"
    if path.startswith(("http://", "https://")):
        return path
    return request.build_absolute_uri(static(path))


def _json_ld(request, *, title, description, url, faq=True, breadcrumb=None):
    site_url = request.build_absolute_uri("/")
    data = [
        {
            "@context": "https://schema.org",
            "@type": "Organization",
            "name": "SIEKE-NET GmbH",
            "url": "https://sieke-net.com",
            "sameAs": ["https://sieke-net.com"],
            "brand": {"@type": "Brand", "name": "Club Zweisam"},
        },
        {
            "@context": "https://schema.org",
            "@type": "WebSite",
            "name": "Club Zweisam",
            "url": site_url,
            "inLanguage": "de-DE",
        },
        {
            "@context": "https://schema.org",
            "@type": "WebPage",
            "name": title,
            "description": description,
            "url": url,
            "inLanguage": "de-DE",
        },
    ]
    if faq:
        data.append(
            {
                "@context": "https://schema.org",
                "@type": "FAQPage",
                "mainEntity": [
                    {
                        "@type": "Question",
                        "name": question,
                        "acceptedAnswer": {"@type": "Answer", "text": answer},
                    }
                    for question, answer in FAQ
                ],
            }
        )
    if breadcrumb:
        data.append(
            {
                "@context": "https://schema.org",
                "@type": "BreadcrumbList",
                "itemListElement": [
                    {
                        "@type": "ListItem",
                        "position": index,
                        "name": label,
                        "item": item_url,
                    }
                    for index, (label, item_url) in enumerate(breadcrumb, start=1)
                ],
            }
        )
    return json.dumps(data, ensure_ascii=False)


def landing_seo(request):
    settings = LandingSettings.load()
    title = settings.seo_title or "Club Zweisam – Geschützter Raum für eure Beziehung"
    description = settings.seo_description or (
        "Club Zweisam begleitet Paare durch Alltag, Nähe und schwierige Gespräche – "
        "mit Consent, Diskretion und optionaler Begleitung."
    )
    canonical = request.build_absolute_uri("/")
    return {
        "title": title,
        "description": description,
        "robots": "index, follow, max-image-preview:large, max-snippet:-1",
        "canonical": canonical,
        "og_title": title,
        "og_description": description,
        "og_image": _absolute_image(request, settings.og_image),
        "og_type": "website",
        "json_ld": _json_ld(request, title=title, description=description, url=canonical),
    }


def page_seo(request, page):
    title = page.seo_title or f"{page.title} – Club Zweisam"
    description = page.seo_description or strip_tags(page.content_html).strip()[:160]
    canonical = (
        request.build_absolute_uri(page.get_absolute_url())
        if hasattr(page, "get_absolute_url")
        else request.build_absolute_uri()
    )
    robots = (
        "index, follow, max-image-preview:large, max-snippet:-1"
        if page.is_seo_indexable
        else "noindex, follow"
    )
    image = _absolute_image(request, page.og_image)
    return {
        "title": title,
        "description": unescape(description),
        "robots": robots,
        "canonical": canonical,
        "og_title": title,
        "og_description": unescape(description),
        "og_image": image,
        "og_type": "website",
        "json_ld": _json_ld(
            request,
            title=title,
            description=description,
            url=canonical,
            faq=False,
            breadcrumb=[
                ("Startseite", request.build_absolute_uri("/")),
                (page.title, canonical),
            ],
        ),
    }
