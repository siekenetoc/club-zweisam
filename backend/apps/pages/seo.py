import json
from html import unescape
from mimetypes import guess_type

from django.conf import settings as django_settings
from django.templatetags.static import static
from django.utils.html import strip_tags

from apps.pages.models import LandingFaq, LandingSection, LandingSettings
from apps.pages.site import (
    OPERATOR_CITY,
    OPERATOR_COUNTRY,
    OPERATOR_EMAIL,
    OPERATOR_NAME,
    OPERATOR_PHONE_SCHEMA,
    OPERATOR_POSTAL_CODE,
    OPERATOR_STREET,
    OPERATOR_URL,
    SITE_NAME,
)

WEBAPP_DESCRIPTION = (
    "Geschützter Online-Raum für Paare mit Chat, Kalender, Deep Talk, "
    "Consent-Funktionen und optionaler Begleitung."
)


def active_landing_faqs(registration_enabled=None):
    if registration_enabled is None:
        registration_enabled = getattr(django_settings, "REGISTRATION_ENABLED", True)
    return [
        {
            "question": item.question,
            "answer": item.resolved_answer(registration_enabled),
        }
        for item in LandingFaq.objects.filter(is_active=True).order_by("order", "id")
    ]


def _absolute_image(request, value):
    path = value or "brand/og-default.png"
    if path.startswith(("http://", "https://")):
        return path
    return request.build_absolute_uri(static(path))


def _image_type(value):
    path = value or "brand/og-default.png"
    content_type = guess_type(path)[0]
    if content_type and content_type.startswith("image/"):
        return content_type
    return "image/png"


def _json_ld(
    request,
    *,
    title,
    description,
    url,
    faq_items=None,
    breadcrumb=None,
    date_modified=None,
):
    site_url = request.build_absolute_uri("/")
    organization_id = f"{site_url}#organization"
    website_id = f"{site_url}#website"
    webapp_id = f"{site_url}#webapp"
    page_id = f"{url}#webpage"

    webpage = {
        "@type": "WebPage",
        "@id": page_id,
        "name": title,
        "description": description,
        "url": url,
        "inLanguage": "de-DE",
        "isPartOf": {"@id": website_id},
        "publisher": {"@id": organization_id},
        "about": {"@id": webapp_id},
    }
    if date_modified:
        webpage["dateModified"] = date_modified
    graph = [
        {
            "@type": "Organization",
            "@id": organization_id,
            "name": OPERATOR_NAME,
            "url": OPERATOR_URL,
            "logo": {
                "@type": "ImageObject",
                "url": request.build_absolute_uri(static("brand/icon-512.png")),
            },
            "email": OPERATOR_EMAIL,
            "telephone": OPERATOR_PHONE_SCHEMA,
            "address": {
                "@type": "PostalAddress",
                "streetAddress": OPERATOR_STREET,
                "postalCode": OPERATOR_POSTAL_CODE,
                "addressLocality": OPERATOR_CITY,
                "addressCountry": OPERATOR_COUNTRY,
            },
            "contactPoint": {
                "@type": "ContactPoint",
                "contactType": "customer support",
                "telephone": OPERATOR_PHONE_SCHEMA,
                "email": OPERATOR_EMAIL,
                "availableLanguage": ["de"],
            },
            "areaServed": {"@type": "Country", "name": "Deutschland"},
            "sameAs": [OPERATOR_URL],
            "brand": {"@type": "Brand", "name": SITE_NAME},
        },
        {
            "@type": "WebSite",
            "@id": website_id,
            "name": SITE_NAME,
            "url": site_url,
            "inLanguage": "de-DE",
            "publisher": {"@id": organization_id},
        },
        webpage,
        {
            "@type": "WebApplication",
            "@id": webapp_id,
            "name": SITE_NAME,
            "url": site_url,
            "description": WEBAPP_DESCRIPTION,
            "applicationCategory": "LifestyleApplication",
            "operatingSystem": "Web",
            "browserRequirements": "Requires JavaScript and a modern browser",
            "inLanguage": "de-DE",
            "audience": {"@type": "PeopleAudience", "suggestedMinAge": 18},
            "publisher": {"@id": organization_id},
        },
    ]
    if faq_items:
        graph.append(
            {
                "@type": "FAQPage",
                "@id": f"{url}#faq",
                "mainEntity": [
                    {
                        "@type": "Question",
                        "name": item["question"],
                        "acceptedAnswer": {"@type": "Answer", "text": item["answer"]},
                    }
                    for item in faq_items
                ],
            }
        )
    if breadcrumb:
        graph.append(
            {
                "@type": "BreadcrumbList",
                "@id": f"{url}#breadcrumb",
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
    return json.dumps(
        {"@context": "https://schema.org", "@graph": graph},
        ensure_ascii=False,
    )


def landing_seo(request, faq_items=None):
    landing_settings = LandingSettings.load()
    title = landing_settings.seo_title or "Club Zweisam – Geschützter Raum für eure Beziehung"
    description = landing_settings.seo_description or (
        "Club Zweisam begleitet Paare durch Alltag, Nähe und schwierige Gespräche – "
        "mit Consent, Diskretion und optionaler Begleitung."
    )
    canonical = request.build_absolute_uri("/")
    if faq_items is None:
        faq_items = active_landing_faqs()
    updated_candidates = [
        landing_settings.updated_at,
        LandingSection.objects.filter(is_active=True)
        .order_by("-updated_at")
        .values_list("updated_at", flat=True)
        .first(),
        LandingFaq.objects.filter(is_active=True)
        .order_by("-updated_at")
        .values_list("updated_at", flat=True)
        .first(),
    ]
    updated_candidates = [value for value in updated_candidates if value]
    date_modified = max(updated_candidates).isoformat() if updated_candidates else None
    return {
        "title": title,
        "description": description,
        "robots": "index, follow, max-image-preview:large, max-snippet:-1",
        "canonical": canonical,
        "og_title": title,
        "og_description": description,
        "og_image": _absolute_image(request, landing_settings.og_image),
        "og_image_type": _image_type(landing_settings.og_image),
        "og_image_alt": "Club Zweisam – Für euch zwei. Und die, die euch begleiten.",
        "og_type": "website",
        "json_ld": _json_ld(
            request,
            title=title,
            description=description,
            url=canonical,
            faq_items=faq_items,
            date_modified=date_modified,
        ),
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
        "og_image_type": _image_type(page.og_image),
        "og_image_alt": page.title,
        "og_type": "website",
        "json_ld": _json_ld(
            request,
            title=title,
            description=description,
            url=canonical,
            faq_items=[],
            date_modified=page.updated_at.isoformat() if page.updated_at else None,
            breadcrumb=[
                ("Startseite", request.build_absolute_uri("/")),
                (page.title, canonical),
            ],
        ),
    }
