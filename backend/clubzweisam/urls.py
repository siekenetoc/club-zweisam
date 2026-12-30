from django.conf import settings
from django.contrib import admin
from django.urls import include, path, re_path
from django.views.generic import RedirectView
from django.views.static import serve

from apps.accounts.views import GatedSignupView
from apps.core.views import HealthView, app_search
from apps.lounge.views import mood_dashboard
from apps.pages.sitemaps import LandingSitemap, PublicPageSitemap
from apps.pages.views import instagram_media, llms_txt, public_sitemap, robots_txt

sitemaps = {"landing": LandingSitemap, "pages": PublicPageSitemap}

urlpatterns = [
    path("", include("apps.clubroom.urls")),
    path("", include("apps.accounts.urls")),
    path("accounts/signup/", GatedSignupView.as_view(), name="account_signup"),
    path("accounts/", include("allauth.urls")),
    path("separee/", include("apps.roulette.urls")),
    path("gemeinsamkeiten/", include("apps.vitrine.urls")),
    path("wuensche/", include("apps.wishes.urls")),
    path("spielraum/", include("apps.playbook.urls")),
    path(
        "vitrine/",
        RedirectView.as_view(pattern_name="vitrine:index", permanent=True),
    ),
    path(
        "concierge/",
        RedirectView.as_view(pattern_name="wishes:index", permanent=True),
    ),
    path(
        "playbook/",
        RedirectView.as_view(pattern_name="playbook:index", permanent=True),
    ),
    path("lounge/", include("apps.lounge.urls")),
    path("stimmung/", mood_dashboard, name="mood"),
    path("logbuch/", include("apps.feed.urls")),
    path("deep-talk/", include("apps.deep_talk.urls")),
    path("krisenmodus/", include("apps.crisis.urls")),
    path("punkte/", include("apps.points.urls")),
    path("kalender/", include("apps.calendar.urls")),
    path("live/", include("apps.core.urls")),
    path("api/v1/", include("apps.api.urls")),
    path("nachrichten/", include("apps.messaging.urls")),
    path("galerie/", include("apps.gallery.urls")),
    path("erkenntnisse/", include("apps.insights.urls")),
    path("momente/", include("apps.moments.urls")),
    path("vorlieben/", include("apps.preferences.urls")),
    path("", include("apps.profiles.urls")),
    path("vorschlaege/", include("apps.proposals.urls")),
    path("zeitkapseln/", include("apps.capsules.urls")),
    path("datenight/", include("apps.calendar.datenight_urls")),
    path("management/content-studio/", include("apps.content_studio.urls")),
    path("management/", include("apps.admin_panel.urls")),
    path("seite/", include("apps.pages.urls")),
    path("interesse/", include("apps.waitlist.urls")),
    path("danke/", include("apps.gratitude.urls")),
    path("suche/", app_search, name="search"),
    path("healthz", HealthView.as_view(), name="healthz"),
    path("robots.txt", robots_txt, name="robots_txt"),
    path("llms.txt", llms_txt, name="llms_txt"),
    path("sitemap.xml", public_sitemap, {"sitemaps": sitemaps}, name="sitemap"),
    path("admin/", admin.site.urls),
    re_path(
        r"^media/pages/instagram/(?P<path>[^/]+\.webp)$",
        instagram_media,
        name="instagram_media",
    ),
    re_path(
        r"^media/(?P<path>.*)$",
        serve,
        {"document_root": settings.MEDIA_ROOT},
    ),
]
