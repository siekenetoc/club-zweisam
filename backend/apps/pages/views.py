from django.http import HttpResponse
from django.shortcuts import get_object_or_404, render

from apps.pages.models import StaticPage
from apps.pages.seo import page_seo


def page_detail(request, slug):
    page = get_object_or_404(StaticPage, slug=slug, is_published=True)
    return render(
        request,
        "pages/page.html",
        {"page": page, "seo": page_seo(request, page)},
    )


def robots_txt(request):
    content = "\n".join(
        [
            "User-agent: *",
            "Allow: /",
            "Disallow: /accounts/",
            "Disallow: /registrieren/",
            "Disallow: /interesse/",
            "Disallow: /anmelden/",
            "Disallow: /konto/",
            "Disallow: /clubraum/",
            "Disallow: /lounge/",
            "Disallow: /nachrichten/",
            "Disallow: /kalender/",
            "Disallow: /separee/",
            "Disallow: /vorlieben/",
            "Disallow: /vorschlaege/",
            "Disallow: /zeitkapseln/",
            "Disallow: /datenight/",
            "Disallow: /stimmung/",
            "Disallow: /galerie/",
            "Disallow: /momente/",
            "Disallow: /erkenntnisse/",
            "Disallow: /logbuch/",
            "Disallow: /punkte/",
            "Disallow: /krisenmodus/",
            "Disallow: /deep-talk/",
            "Disallow: /spielraum/",
            "Disallow: /gemeinsamkeiten/",
            "Disallow: /wuensche/",
            "Disallow: /playbook/",
            "Disallow: /vitrine/",
            "Disallow: /concierge/",
            "Disallow: /einladung/",
            "Disallow: /management/",
            "Disallow: /admin/",
            "Disallow: /api/",
            "Disallow: /media/",
            "Sitemap: https://club-zweisam.de/sitemap.xml",
            "",
        ]
    )
    return HttpResponse(content, content_type="text/plain")
