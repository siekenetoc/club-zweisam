from django.conf import settings
from django.contrib import admin
from django.urls import include, path, re_path
from django.views.static import serve

from apps.core.views import HealthView
from apps.lounge.views import mood_dashboard

urlpatterns = [
    path("", include("apps.clubroom.urls")),
    path("", include("apps.accounts.urls")),
    path("accounts/", include("allauth.urls")),
    path("separee/", include("apps.roulette.urls")),
    path("vitrine/", include("apps.vitrine.urls")),
    path("concierge/", include("apps.wishes.urls")),
    path("playbook/", include("apps.playbook.urls")),
    path("lounge/", include("apps.lounge.urls")),
    path("stimmung/", mood_dashboard, name="mood"),
    path("logbuch/", include("apps.feed.urls")),
    path("deep-talk/", include("apps.deep_talk.urls")),
    path("krisenmodus/", include("apps.crisis.urls")),
    path("punkte/", include("apps.points.urls")),
    path("kalender/", include("apps.calendar.urls")),
    path("api/v1/", include("apps.api.urls")),
    path("nachrichten/", include("apps.messaging.urls")),
    path("galerie/", include("apps.gallery.urls")),
    path("erkenntnisse/", include("apps.insights.urls")),
    path("momente/", include("apps.moments.urls")),
    path("vorlieben/", include("apps.preferences.urls")),
    path("datenight/", include("apps.calendar.datenight_urls")),
    path("management/", include("apps.admin_panel.urls")),
    path("seite/", include("apps.pages.urls")),
    path("healthz", HealthView.as_view(), name="healthz"),
    path("admin/", admin.site.urls),
    re_path(
        r"^media/(?P<path>.*)$",
        serve,
        {"document_root": settings.MEDIA_ROOT},
    ),
]
