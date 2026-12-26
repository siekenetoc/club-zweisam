import base64
import re

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from apps.accounts.models import User
from apps.clubroom.services import create_clubroom
from apps.pages.models import (
    LandingSection,
    LandingSettings,
    NavigationItem,
    PageMedia,
    StaticPage,
)

pytestmark = pytest.mark.django_db

PNG_BYTES = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk"
    "+A8AAQUBAScY42YAAAAASUVORK5CYII="
)


def make_superuser():
    return User.objects.create_superuser(
        username="root", email="root@example.com", password="sehr-geheim-1234"
    )


def make_staff(username="staff", platform_admin=False):
    user = User.objects.create_user(
        username=username,
        email=f"{username}@example.com",
        password="sehr-geheim-1234",
        is_staff=True,
    )
    if platform_admin:
        from django.contrib.auth.models import Group

        group, _ = Group.objects.get_or_create(name="Plattform-Admin")
        user.groups.add(group)
    return user


def test_seed_pages_exist_and_are_public(client):
    assert StaticPage.objects.count() == 5
    for slug in ("agb", "impressum", "datenschutz", "partner", "disclaimer"):
        page = StaticPage.objects.get(slug=slug)
        assert page.is_published is True
        response = client.get(reverse("pages:detail", kwargs={"slug": slug}))
        assert response.status_code == 200
        assert page.title in response.content.decode()


def test_unpublished_page_is_hidden(client):
    page = StaticPage.objects.get(slug="agb")
    page.is_published = False
    page.save(update_fields=["is_published"])
    assert client.get(reverse("pages:detail", kwargs={"slug": "agb"})).status_code == 404
    assert client.get(reverse("pages:detail", kwargs={"slug": "unbekannt"})).status_code == 404


def test_footer_links_to_pages(client):
    content = client.get(reverse("clubroom:home")).content.decode()
    for slug in ("agb", "impressum", "datenschutz", "partner", "disclaimer"):
        assert reverse("pages:detail", kwargs={"slug": slug}) in content


def test_only_platform_admins_can_edit(client):
    page = StaticPage.objects.get(slug="agb")
    change_url = reverse("admin:pages_staticpage_change", args=[page.pk])

    superuser = make_superuser()
    client.force_login(superuser)
    assert client.get(change_url).status_code == 200

    staff = make_staff("staff")
    client.force_login(staff)
    assert client.get(change_url).status_code == 403

    platform_admin = make_staff("platform", platform_admin=True)
    client.force_login(platform_admin)
    assert client.get(change_url).status_code == 200
    assert client.get(reverse("admin:pages_staticpage_add")).status_code == 200


def test_admin_uses_local_tinymce(client):
    page = StaticPage.objects.get(slug="agb")
    client.force_login(make_superuser())
    content = client.get(reverse("admin:pages_staticpage_change", args=[page.pk])).content.decode()
    assert "dist/tinymce/tinymce.min.js" in content
    assert "js/tinymce-init.js" in content
    assert "tinymce-editor" in content
    assert "cdn" not in content.lower()


def test_image_upload_through_admin(client, settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    page = StaticPage.objects.get(slug="agb")
    client.force_login(make_superuser())
    change_url = reverse("admin:pages_staticpage_change", args=[page.pk])
    form_html = client.get(change_url).content.decode()
    match = re.search(r'name="([^"]+)-TOTAL_FORMS"', form_html)
    assert match is not None
    prefix = match.group(1)

    upload = SimpleUploadedFile("bild.png", PNG_BYTES, content_type="image/png")
    data = {
        "title": page.title,
        "slug": page.slug,
        "content_html": page.content_html,
        "is_published": "on",
        f"{prefix}-TOTAL_FORMS": "1",
        f"{prefix}-INITIAL_FORMS": "0",
        f"{prefix}-MIN_NUM_FORMS": "0",
        f"{prefix}-MAX_NUM_FORMS": "1000",
        f"{prefix}-0-file": upload,
        f"{prefix}-0-alt_text": "Ein Testbild",
    }
    response = client.post(change_url, data, follow=True)
    assert response.status_code == 200
    media = PageMedia.objects.get(page=page)
    assert media.alt_text == "Ein Testbild"
    assert media.file.name.startswith("pages/")

    page.refresh_from_db()
    assert page.updated_by.username == "root"
    public = client.get(reverse("pages:detail", kwargs={"slug": "agb"}))
    content = public.content.decode()
    assert "Ein Testbild" in content
    assert media.file.url in content


def test_landing_content_and_footer_menu_are_editable(client):
    settings = LandingSettings.load()
    settings.hero_title = "Ein eigener Titel"
    settings.hero_text = "Ein eigener Einleitungstext."
    settings.save()
    LandingSection.objects.create(
        title="Eigener Bereich",
        body_html="<p>Eigener <strong>Inhalt</strong>.</p>",
        order=1,
    )
    NavigationItem.objects.create(
        label="Eigener Link", url="/seite/partner/", location="footer", order=1
    )
    content = client.get(reverse("clubroom:home")).content.decode()
    assert "Ein eigener Titel" in content
    assert "Ein eigener Einleitungstext." in content
    assert "Eigener Bereich" in content
    assert "Eigener <strong>Inhalt</strong>." in content
    assert "Eigener Link" in content


def test_authenticated_navigation_contains_module_links(client):
    from apps.clubroom.models import Membership
    from apps.clubroom.permissions import OWNER
    from apps.clubroom.services import create_clubroom

    user = User.objects.create_user(
        username="navuser", email="nav@example.com", password="sehr-geheim-1234"
    )
    create_clubroom(user=user, name="Nav Raum", safe_word="Anker")
    other = User.objects.create_user(
        username="navpartner", email="navpartner@example.com", password="sehr-geheim-1234"
    )
    Membership.objects.create(clubroom=user.memberships.first().clubroom, user=other, role=OWNER)
    client.force_login(user)
    content = client.get(reverse("clubroom:home")).content.decode()
    assert 'aria-label="Hauptnavigation"' in content
    assert 'aria-label="Rubriken"' in content
    assert "Lounge" in content
    assert "Séparée" in content
    assert "Profil" in content


def test_platform_admin_edits_landing_with_tinymce(client):
    section = LandingSection.objects.create(title="Admin-Bereich", body_html="<p>Text</p>")
    platform = make_staff("landingadmin", platform_admin=True)
    client.force_login(platform)
    response = client.get(reverse("admin:pages_landingsection_change", args=[section.pk]))
    assert response.status_code == 200
    content = response.content.decode()
    assert "tinymce-editor" in content
    assert "dist/tinymce/tinymce.min.js" in content

    staff = make_staff("landingstaff")
    client.force_login(staff)
    assert (
        client.get(reverse("admin:pages_landingsection_change", args=[section.pk])).status_code
        == 403
    )


def test_landing_has_public_seo_and_open_graph(client):
    response = client.get(reverse("clubroom:home"))
    content = response.content.decode()
    assert response.status_code == 200
    assert '<meta name="robots" content="index, follow' in content
    assert '<meta property="og:title"' in content
    assert '<meta property="og:image"' in content
    assert 'rel="canonical"' in content
    assert "application/ld+json" in content
    assert content.count("<h1") == 1
    assert "Häufige Fragen" in content
    assert "Cookie-Hinweis" in content
    assert "cz-cookie-notice-v1" in content
    assert reverse("pages:detail", kwargs={"slug": "datenschutz"}) in content


def test_private_pages_are_noindex(client):
    user = User.objects.create_user(
        username="seo", email="seo@example.com", password="sehr-geheim-1234"
    )
    client.force_login(user)
    response = client.get(reverse("accounts:profile"))
    assert response.status_code == 200
    assert response.headers["X-Robots-Tag"].startswith("noindex")
    assert '<meta name="robots" content="noindex' in response.content.decode()


def test_robots_and_sitemap_are_public(client):
    robots = client.get(reverse("robots_txt"))
    assert robots.status_code == 200
    assert "Sitemap:" in robots.content.decode()
    assert "Disallow: /lounge/" in robots.content.decode()

    sitemap_response = client.get(reverse("sitemap"))
    assert sitemap_response.status_code == 200
    assert b"<urlset" in sitemap_response.content
    assert b"<loc>" in sitemap_response.content


def test_legal_page_has_single_stand_line(client):
    content = client.get(reverse("pages:detail", kwargs={"slug": "agb"})).content.decode()
    assert content.count("Stand:") == 1


def test_legal_pages_cover_matomo_and_widerruf(client):
    privacy = client.get(reverse("pages:detail", kwargs={"slug": "datenschutz"})).content.decode()
    assert "7. Reichweitenmessung mit Matomo" in privacy
    assert "analytics.sieke-net.com" in privacy
    assert "ohne Cookies" in privacy
    assert "Art. 6 Abs. 1 lit. f DSGVO" in privacy
    assert "9. Speicherdauer" in privacy
    assert "10. Eure Rechte" in privacy

    agb = client.get(reverse("pages:detail", kwargs={"slug": "agb"})).content.decode()
    assert "14. Widerrufsrecht für Verbraucher" in agb
    assert "14 Tage" in agb
    assert "15. Kontakt" in agb
    assert "§ 356 Abs. 4 BGB" in agb


def test_matomo_tracking_is_loaded_once_with_noscript_fallback(client):
    content = client.get(reverse("clubroom:home")).content.decode()
    assert content.count('id="matomo-init"') == 1
    assert "https://analytics.sieke-net.com/" in content
    assert '["setSiteId", "72"]' in content
    assert '["disableCookies"]' in content
    assert '["trackPageView"]' in content
    assert "matomo.js" in content
    assert "<noscript>" in content
    assert "matomo.php?idsite=72&amp;rec=1" in content


def test_renamed_module_urls_and_redirects(client):
    user = User.objects.create_user(
        username="urlcheck", email="urlcheck@example.com", password="sehr-geheim-1234"
    )
    create_clubroom(user=user, name="URL-Raum", safe_word="Anker")
    client.force_login(user)

    for path in ("/gemeinsamkeiten/", "/wuensche/", "/spielraum/"):
        assert client.get(path).status_code == 200
    assert client.get("/vitrine/").status_code == 301
    assert client.get("/vitrine/").headers["Location"] == "/gemeinsamkeiten/"
    assert client.get("/concierge/").status_code == 301
    assert client.get("/concierge/").headers["Location"] == "/wuensche/"
    assert client.get("/playbook/").status_code == 301
    assert client.get("/playbook/").headers["Location"] == "/spielraum/"
