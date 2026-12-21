import json
import re
from html import unescape

import pytest
from django.test import override_settings
from django.urls import reverse

from apps.accounts.models import User
from apps.pages.models import LandingFaq, StaticPage

pytestmark = pytest.mark.django_db


def _landing_json_ld(client):
    response = client.get(reverse("clubroom:home"))
    assert response.status_code == 200
    content = response.content.decode()
    scripts = re.findall(
        r'<script type="application/ld\+json">(.*?)</script>',
        content,
        re.DOTALL,
    )
    assert len(scripts) == 1
    return content, json.loads(scripts[0])


def test_landing_structured_data_contains_entity_graph_and_faq_parity(client):
    content, data = _landing_json_ld(client)
    assert data["@context"] == "https://schema.org"
    graph = {item["@type"]: item for item in data["@graph"]}

    organization = graph["Organization"]
    assert organization["name"] == "SIEKE-NET GmbH"
    assert organization["telephone"] == "+49 5085 217303"
    assert organization["email"] == "info@sieke-net.com"
    assert organization["address"] == {
        "@type": "PostalAddress",
        "streetAddress": "Ramlinger Str. 43A",
        "postalCode": "31303",
        "addressLocality": "Burgdorf OT Ehlershausen",
        "addressCountry": "DE",
    }
    assert organization["contactPoint"]["@type"] == "ContactPoint"
    assert organization["contactPoint"]["availableLanguage"] == ["de"]

    website = graph["WebSite"]
    assert website["publisher"]["@id"] == organization["@id"]
    assert website["inLanguage"] == "de-DE"

    page = graph["WebPage"]
    assert page["isPartOf"]["@id"] == website["@id"]
    assert page["publisher"]["@id"] == organization["@id"]
    assert page["about"]["@id"] == graph["WebApplication"]["@id"]

    webapp = graph["WebApplication"]
    assert webapp["applicationCategory"] == "LifestyleApplication"
    assert webapp["audience"]["suggestedMinAge"] == 18
    assert webapp["publisher"]["@id"] == organization["@id"]

    visible = unescape(content)
    structured_faq = graph["FAQPage"]["mainEntity"]
    assert len(structured_faq) == LandingFaq.objects.filter(is_active=True).count()
    for item in structured_faq:
        assert item["name"] in visible
        assert item["acceptedAnswer"]["text"] in visible


@override_settings(REGISTRATION_ENABLED=False)
def test_landing_faq_matches_waitlist_state(client):
    content, data = _landing_json_ld(client)
    graph = {item["@type"]: item for item in data["@graph"]}
    faq = {
        item["name"]: item["acceptedAnswer"]["text"]
        for item in graph["FAQPage"]["mainEntity"]
    }
    waitlist_answer = (
        "Auf die Warteliste setzen, zum Start informiert werden und anschließend "
        "euren Clubraum gründen."
    )
    assert faq["Wie starten wir?"] == waitlist_answer
    assert waitlist_answer in unescape(content)
    assert "/interesse/" in content


def test_landing_has_direct_answer_semantics_and_nap(client):
    response = client.get(reverse("clubroom:home"))
    content = response.content.decode()
    assert content.count("<h1") == 1
    assert 'id="was-ist-club-zweisam"' in content
    assert "Was ist Club Zweisam?" in content
    assert "Für wen nicht:" in content
    assert "ersetzt keine Therapie" in content
    for item in LandingFaq.objects.filter(is_active=True):
        assert f'<h3 class="inline font-medium text-stone-100">{item.question}</h3>' in content

    assert '<meta property="og:image:type" content="image/png" />' in content
    assert '<meta property="og:image:secure_url"' in content
    assert '<meta property="og:image:alt"' in content
    assert '<meta name="twitter:image:alt"' in content

    assert "Ramlinger Str. 43A, 31303 Burgdorf OT Ehlershausen" in content
    assert "tel:+495085217303" in content
    assert "mailto:info@sieke-net.com" in content


def test_legal_and_trust_pages_are_indexable_and_in_sitemap(client):
    for slug in ("agb", "impressum", "datenschutz", "partner", "disclaimer"):
        page = StaticPage.objects.get(slug=slug)
        assert page.is_seo_indexable is True
        response = client.get(reverse("pages:detail", kwargs={"slug": slug}))
        assert '<meta name="robots" content="index, follow' in response.content.decode()

    sitemap = client.get(reverse("sitemap"), secure=True)
    assert sitemap.status_code == 200
    xml = sitemap.content.decode()
    assert "https://testserver/" in xml, xml
    for slug in ("agb", "impressum", "datenschutz", "partner", "disclaimer"):
        assert f"https://testserver/seite/{slug}/" in xml
    for loc in re.findall(r"<loc>(.*?)</loc>", xml):
        assert loc.startswith("https://")


def test_robots_is_dynamic_and_allows_ai_crawlers_public_content(client):
    response = client.get(reverse("robots_txt"), secure=True)
    assert response.status_code == 200
    assert response["Content-Type"].startswith("text/plain")
    content = response.content.decode()
    assert "Sitemap: https://testserver/sitemap.xml" in content
    for crawler in ("GPTBot", "OAI-SearchBot", "ClaudeBot", "PerplexityBot"):
        assert f"User-agent: {crawler}" in content
    assert "Allow: /llms.txt" in content
    assert "Allow: /media/pages/" in content
    assert "Disallow: /lounge/" in content
    assert "Disallow: /admin/" in content
    assert "Disallow: /media/" in content


def test_llms_txt_is_public_and_citeable(client):
    response = client.get(reverse("llms_txt"), secure=True)
    assert response.status_code == 200
    assert response["Content-Type"].startswith("text/plain")
    assert not response.headers.get("X-Robots-Tag", "").startswith("noindex")
    content = response.content.decode()
    assert "# Club Zweisam" in content
    assert "SIEKE-NET GmbH" in content
    assert "Ramlinger Str. 43A, 31303 Burgdorf OT Ehlershausen, Deutschland" in content
    assert "info@sieke-net.com" in content
    assert "Kein Therapieersatz und kein Notdienst" in content
    assert "https://testserver/seite/impressum/" in content
    assert "https://testserver/seite/datenschutz/" in content
    assert "https://testserver/sitemap.xml" in content
    assert "https://testserver/registrieren/" in content
    for private_path in ("/lounge/", "/clubraum/", "/admin/", "/management/", "/api/"):
        assert f"testserver{private_path}" not in content


@override_settings(REGISTRATION_ENABLED=False)
def test_llms_txt_links_waitlist_before_launch(client):
    content = client.get(reverse("llms_txt"), secure=True).content.decode()
    assert "https://testserver/interesse/" in content
    assert "https://testserver/registrieren/" not in content


def test_faq_admin_is_platform_admin_only(client):
    faq = LandingFaq.objects.first()
    change_url = reverse("admin:pages_landingfaq_change", args=[faq.pk])
    staff = User.objects.create_user(
        username="staff",
        email="staff@example.com",
        password="sehr-geheim-1234",
        is_staff=True,
    )
    client.force_login(staff)
    assert client.get(change_url).status_code == 403
    superuser = User.objects.create_superuser(
        username="root",
        email="root@example.com",
        password="sehr-geheim-1234",
    )
    client.force_login(superuser)
    assert client.get(change_url).status_code == 200
