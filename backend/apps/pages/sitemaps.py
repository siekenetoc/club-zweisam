from django.contrib.sitemaps import Sitemap
from django.utils import timezone

from apps.pages.models import LandingSettings, StaticPage


class LandingSitemap(Sitemap):
    protocol = "https"
    changefreq = "weekly"
    priority = 1.0

    def items(self):
        return ["/"]

    def location(self, item):
        return item

    def lastmod(self, item):
        return LandingSettings.load().updated_at


class PublicPageSitemap(Sitemap):
    protocol = "https"
    changefreq = "monthly"
    priority = 0.4

    def items(self):
        return StaticPage.objects.filter(is_published=True, is_seo_indexable=True).order_by("slug")

    def location(self, item):
        return f"/seite/{item.slug}/"

    def lastmod(self, item):
        return item.updated_at or timezone.now()
