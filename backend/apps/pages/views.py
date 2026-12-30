from pathlib import Path

from django.conf import settings
from django.contrib.sites.requests import RequestSite
from django.core.paginator import EmptyPage, PageNotAnInteger
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, render
from django.template.response import TemplateResponse
from django.views.static import serve as static_serve

from apps.pages.llms import llms_txt_content
from apps.pages.models import StaticPage
from apps.pages.seo import page_seo

AI_CRAWLERS = (
    "GPTBot",
    "OAI-SearchBot",
    "ChatGPT-User",
    "ClaudeBot",
    "Claude-User",
    "PerplexityBot",
    "Google-Extended",
    "Applebot-Extended",
    "CCBot",
)

ROBOTS_ALLOWS = ("/", "/seite/", "/static/", "/llms.txt", "/media/pages/")

ROBOTS_DISALLOWS = (
    "/accounts/",
    "/registrieren/",
    "/interesse/",
    "/anmelden/",
    "/konto/",
    "/clubraum/",
    "/lounge/",
    "/nachrichten/",
    "/kalender/",
    "/separee/",
    "/vorlieben/",
    "/vorschlaege/",
    "/zeitkapseln/",
    "/datenight/",
    "/stimmung/",
    "/galerie/",
    "/momente/",
    "/erkenntnisse/",
    "/logbuch/",
    "/punkte/",
    "/krisenmodus/",
    "/deep-talk/",
    "/spielraum/",
    "/gemeinsamkeiten/",
    "/wuensche/",
    "/playbook/",
    "/vitrine/",
    "/concierge/",
    "/einladung/",
    "/management/",
    "/admin/",
    "/api/",
    "/suche/",
    "/danke/",
    "/live/",
    "/media/",
)


def _robots_rules():
    return [f"Allow: {path}" for path in ROBOTS_ALLOWS] + [
        f"Disallow: {path}" for path in ROBOTS_DISALLOWS
    ]


def instagram_media(request, path):
    response = static_serve(
        request,
        path,
        document_root=Path(settings.MEDIA_ROOT) / "pages" / "instagram",
    )
    if response.status_code == 200:
        response["Content-Type"] = "image/webp"
        response["Cache-Control"] = "public, max-age=86400"
    return response


def page_detail(request, slug):
    page = get_object_or_404(StaticPage, slug=slug, is_published=True)
    return render(
        request,
        "pages/page.html",
        {"page": page, "seo": page_seo(request, page)},
    )


def llms_txt(request):
    return HttpResponse(
        llms_txt_content(request),
        content_type="text/plain; charset=utf-8",
    )


def robots_txt(request):
    lines = ["User-agent: *", *_robots_rules(), ""]
    for crawler in AI_CRAWLERS:
        lines.extend([f"User-agent: {crawler}", *_robots_rules(), ""])
    lines.append(f"Sitemap: {request.build_absolute_uri('/sitemap.xml')}")
    lines.append("")
    return HttpResponse("\n".join(lines), content_type="text/plain; charset=utf-8")


def public_sitemap(request, sitemaps):
    site = RequestSite(request)
    page = request.GET.get("p", 1)
    urls = []
    for sitemap in sitemaps.values():
        instance = sitemap() if callable(sitemap) else sitemap
        try:
            urls.extend(instance.get_urls(page=page, site=site, protocol=request.scheme))
        except EmptyPage as exc:
            raise Http404("Sitemap page empty") from exc
        except PageNotAnInteger as exc:
            raise Http404("Invalid sitemap page") from exc
    return TemplateResponse(
        request,
        "sitemap.xml",
        {"urlset": urls},
        content_type="application/xml",
    )
