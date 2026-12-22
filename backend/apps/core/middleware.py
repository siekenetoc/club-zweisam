from django.contrib import messages
from django.shortcuts import redirect

from apps.core.permissions import is_platform_admin
from apps.core.presence import (
    PRESENCE_EXCLUDED_PATH_PARTS,
    RELATIONSHIP_PATH_PREFIXES,
    mark_relationship_activity,
)

APP_PATH_PREFIXES = (
    "/clubraum/",
    "/einladung/",
    "/separee/",
    "/gemeinsamkeiten/",
    "/wuensche/",
    "/spielraum/",
    "/vitrine/",
    "/concierge/",
    "/playbook/",
    "/lounge/",
    "/logbuch/",
    "/deep-talk/",
    "/krisenmodus/",
    "/punkte/",
    "/kalender/",
    "/stimmung/",
    "/nachrichten/",
    "/galerie/",
    "/erkenntnisse/",
    "/momente/",
    "/vorlieben/",
    "/profil/",
    "/willkommen/",
    "/vorschlaege/",
    "/zeitkapseln/",
    "/api/",
    "/konto/",
    "/suche/",
    "/accounts/password/",
    "/accounts/email/",
    "/accounts/social/",
)


class AdminAppAccessMiddleware:
    """Admin-Konten verwalten das Portal, nutzen aber nicht die Dyaden-App."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated and user.is_staff:
            path = request.path_info
            if path == "/" or path.startswith(APP_PATH_PREFIXES):
                messages.warning(
                    request,
                    "Admin-Konto: App-Funktionen sind deaktiviert. "
                    "Für Tests bitte einen separaten Nicht-Staff-Account verwenden.",
                )
                if is_platform_admin(user):
                    return redirect("/management/")
                return redirect("/admin/")
        return self.get_response(request)


class RelationshipPresenceMiddleware:
    """Markiert aktive Nutzung in Beziehungsmodulen, ohne Moduldetails zu speichern."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        self._mark(request)
        return self.get_response(request)

    def _mark(self, request):
        user = getattr(request, "user", None)
        if not user or not user.is_authenticated or user.is_staff:
            return
        path = request.path_info
        if path != "/" and not path.startswith(RELATIONSHIP_PATH_PREFIXES):
            return
        if any(part in path for part in PRESENCE_EXCLUDED_PATH_PARTS):
            return
        if request.headers.get("HX-Request") == "true" and request.method == "GET":
            return
        mark_relationship_activity(user)


class RobotsHeaderMiddleware:
    PUBLIC_EXACT = {
        "/",
        "/registrieren/",
        "/anmelden/",
        "/robots.txt",
        "/llms.txt",
        "/sitemap.xml",
        "/healthz",
    }
    PUBLIC_PREFIXES = ("/static/", "/seite/", "/einladung/", "/accounts/", "/media/pages/")

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        path = request.path
        if path in self.PUBLIC_EXACT or path.startswith(self.PUBLIC_PREFIXES):
            return response
        response["X-Robots-Tag"] = "noindex, nofollow, noarchive"
        return response
