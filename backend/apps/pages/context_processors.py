from django.conf import settings

from apps.pages.models import LandingSection, LandingSettings, NavigationItem
from apps.pages.site import (
    OPERATOR_ADDRESS_LINE,
    OPERATOR_EMAIL,
    OPERATOR_NAME,
    OPERATOR_PHONE_DISPLAY,
    OPERATOR_PHONE_HREF,
)


def site_content(request):
    authenticated = request.user.is_authenticated
    nav_items = NavigationItem.objects.filter(is_active=True).order_by("location", "order", "id")
    header_items = [
        item
        for item in nav_items
        if item.location == NavigationItem.LOCATION_HEADER
        and (authenticated or not item.requires_authentication)
    ]
    footer_items = [
        item
        for item in nav_items
        if item.location == NavigationItem.LOCATION_FOOTER
        and (authenticated or not item.requires_authentication)
    ]
    return {
        "landing": LandingSettings.load(),
        "landing_sections": LandingSection.objects.filter(is_active=True),
        "nav_header_items": header_items,
        "nav_footer_items": footer_items,
        "google_site_verification": getattr(settings, "GOOGLE_SITE_VERIFICATION", ""),
        "bing_site_verification": getattr(settings, "BING_SITE_VERIFICATION", ""),
        "site_identity": {
            "name": OPERATOR_NAME,
            "address_line": OPERATOR_ADDRESS_LINE,
            "phone_display": OPERATOR_PHONE_DISPLAY,
            "phone_href": OPERATOR_PHONE_HREF,
            "email": OPERATOR_EMAIL,
        },
    }
