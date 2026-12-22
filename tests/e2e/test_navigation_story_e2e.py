import os
import re
import time
import uuid
from urllib.parse import urlparse

import pytest
from playwright.sync_api import sync_playwright

pytestmark = pytest.mark.e2e


def base_url():
    return os.environ.get("BASE_URL", "https://localhost")


def confirmation_url_for(page, email):
    deadline = time.time() + 5
    while time.time() < deadline:
        response = page.request.get("http://mailhog:8025/api/v2/messages")
        if response.ok:
            for item in response.json().get("items", []):
                recipients = [
                    f"{recipient.get('Mailbox')}@{recipient.get('Domain')}"
                    for recipient in item.get("To", [])
                ]
                if email not in recipients:
                    continue
                body = item.get("Content", {}).get("Body", "")
                match = re.search(
                    r"https?://[^\s\"'<>]+/accounts/confirm-email/[^\s\"'<>]+",
                    body,
                )
                if match:
                    return match.group(0)
        time.sleep(0.2)
    raise AssertionError(f"Keine Bestätigungs-E-Mail für {email} gefunden")


def test_landing_story_rubrics_and_reduced_motion():
    url = base_url()
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        context = browser.new_context(
            ignore_https_errors=True, viewport={"width": 1440, "height": 950}
        )
        page = context.new_page()
        page.goto(url, wait_until="load")
        assert page.locator("#rubrik-alltag").count() == 1
        assert page.locator("#rubrik-naehe").count() == 1
        assert page.locator("#rubrik-gespraech").count() == 1
        assert page.locator("#rubrik-erinnern").count() == 1
        assert "Vier Bereiche. Je vier Funktionen." in page.content()
        assert page.locator("img[src*='hero-chat']").count() >= 1

        story = page.locator(".landing-story")
        assert story.count() == 1
        title = " ".join((story.locator("#landing-story-title").text_content() or "").split())
        assert title == "Eine kleine Geschichte, die Eure Geschichte werden kann."
        story.scroll_into_view_if_needed()
        page.wait_for_selector(".landing-story.is-enhanced", timeout=5000)
        page.wait_for_selector(".landing-story.is-playing", timeout=5000)
        assert story.locator(".landing-story__beat").count() == 0
        assert "Ein Herz entsteht zwischen ihnen" not in story.inner_text()
        page.wait_for_selector(".landing-story.is-finished", timeout=20000)
        assert story.locator(".landing-story__cta a").first.is_visible()
        assert story.locator(".landing-story__logo-frame").is_visible()
        assert story.locator(".landing-story__logo-word").is_visible()
        assert story.locator(".landing-story__logo-tagline").is_visible()
        tagline = " ".join(
            (story.locator(".landing-story__logo-tagline").text_content() or "").split()
        )
        assert tagline == "Club Zweisam - Ein Raum nur für euch zwei."
        body_opacity = story.locator(".landing-story__figure-body").first.evaluate(
            "(element) => getComputedStyle(element).opacity"
        )
        assert float(body_opacity) == 0
        replay = story.get_by_role("button", name=re.compile("Geschichte noch einmal ansehen"))
        assert replay.is_visible()
        replay.click()
        page.wait_for_selector(".landing-story.is-playing:not(.is-finished)", timeout=5000)
        page.wait_for_timeout(250)
        replay_x = story.locator(".landing-story__figure").first.evaluate(
            "(element) => new DOMMatrix(getComputedStyle(element).transform).m41"
        )
        assert replay_x < 400

        reduced = browser.new_context(
            ignore_https_errors=True,
            reduced_motion="reduce",
            viewport={"width": 390, "height": 844},
        )
        reduced_page = reduced.new_page()
        reduced_page.goto(url, wait_until="load")
        reduced_story = reduced_page.locator(".landing-story")
        reduced_story.scroll_into_view_if_needed()
        assert "is-enhanced" not in (reduced_story.get_attribute("class") or "")
        assert reduced_story.locator(".landing-story__beat").count() == 0
        assert "Ein Herz entsteht zwischen ihnen" not in reduced_story.inner_text()
        assert reduced_story.locator(".landing-story__cta a").first.is_visible()
        assert reduced_story.locator(".landing-story__logo-tagline").is_visible()
        reduced_body_opacity = reduced_story.locator(".landing-story__figure-body").first.evaluate(
            "(element) => getComputedStyle(element).opacity"
        )
        assert float(reduced_body_opacity) == 0
        assert (
            reduced_story.get_by_role(
                "button", name=re.compile("Geschichte noch einmal ansehen")
            ).count()
            == 0
        )
        overflow = reduced_page.evaluate(
            "document.documentElement.scrollWidth > window.innerWidth + 1"
        )
        assert overflow is False
        reduced.close()
        context.close()
        browser.close()


def test_navigation_desktop_tablet_and_mobile():
    url = base_url()
    suffix = uuid.uuid4().hex[:10]
    username = f"e2e_nav_{suffix}"
    email = f"{username}@example.com"
    password = "sehr-geheim-1234"

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        context = browser.new_context(
            ignore_https_errors=True, viewport={"width": 1280, "height": 900}
        )
        page = context.new_page()
        page.goto(f"{url}/registrieren/", wait_until="load")
        page.fill("#id_username", username)
        page.fill("#id_email", email)
        page.fill("#id_password1", password)
        page.fill("#id_password2", password)
        page.check("#id_age_confirmed")
        page.check("#id_tos_accepted")
        page.click("button[type=submit]")
        page.wait_for_url(f"{url}/accounts/confirm-email/")
        activation_path = urlparse(confirmation_url_for(page, email)).path
        page.goto(f"{url}{activation_path}", wait_until="load")
        page.wait_for_url(f"{url}/")
        page.get_by_role("link", name="Clubraum gründen").click()
        page.wait_for_url(f"{url}/clubraum/neu/")
        page.fill("#id_name", f"E2E Nav {suffix}")
        page.fill("#id_safe_word", "Anker")
        page.get_by_role("button", name="Clubraum gründen").click()
        page.wait_for_url(f"{url}/")
        page.goto(f"{url}/lounge/", wait_until="load")

        # Desktop: mega menu with hover, click, Escape and four rubric triggers.
        triggers = page.locator(
            'nav[aria-label="Hauptnavigation"] button[aria-controls^="mega-panel-"]'
        )
        assert triggers.count() == 4
        near = page.locator('button[aria-controls="mega-panel-naehe"]')
        near.hover()
        page.locator("#mega-panel-naehe").wait_for(state="visible", timeout=3000)
        panel = page.locator("#mega-panel-naehe")
        assert "DateNight" in panel.inner_text()
        assert "Spielraum" in panel.inner_text()
        assert "Deep Talk" not in panel.inner_text()
        talk = page.locator('button[aria-controls="mega-panel-gespraech"]')
        talk.click()
        page.locator("#mega-panel-gespraech").wait_for(state="visible", timeout=3000)
        talk_panel = page.locator("#mega-panel-gespraech")
        assert "Deep Talk" in talk_panel.inner_text()
        assert "Gespräch" in talk_panel.inner_text()
        page.keyboard.press("Escape")
        page.locator("#mega-panel-gespraech").wait_for(state="hidden", timeout=3000)
        desktop_dock = page.locator(".mobile-dock")
        assert desktop_dock.is_visible()
        desktop_dock_text = desktop_dock.inner_text()
        for label in ("Lounge", "Séparée", "DateNight", "Chat", "Profil"):
            assert label in desktop_dock_text
        assert desktop_dock.locator("a").count() >= 5
        radius = desktop_dock.evaluate("(element) => getComputedStyle(element).borderRadius")
        assert radius != "0px"
        dock_box = desktop_dock.bounding_box()
        assert dock_box is not None
        assert dock_box["width"] < 800
        assert dock_box["width"] < 1280 - 200

        # Tablet: old fixed dock and hamburger with the four rubrics.
        page.set_viewport_size({"width": 820, "height": 1100})
        page.goto(f"{url}/lounge/", wait_until="load")
        assert page.locator('nav[aria-label="Hauptnavigation"]:visible').count() == 0
        assert page.locator(".mobile-dock").is_visible()
        page.get_by_role("button", name="Menü öffnen").click()
        menu = page.locator("#mobile-menu")
        menu.wait_for(state="visible", timeout=3000)
        menu_text = menu.inner_text()
        for label in ("Alltag", "Nähe", "Gespräch", "Erinnern & Anerkennen", "Überraschungen"):
            assert label in menu_text
        page.keyboard.press("Escape")
        menu.wait_for(state="hidden", timeout=3000)

        # Mobile: old fixed foot bar with elevated DateNight and hamburger rubrics.
        page.set_viewport_size({"width": 390, "height": 844})
        page.goto(f"{url}/lounge/", wait_until="load")
        dock = page.locator(".mobile-dock")
        assert dock.is_visible()
        dock_text = dock.inner_text()
        for label in ("Lounge", "Séparée", "DateNight", "Chat", "Profil"):
            assert label in dock_text
        assert dock.locator("a").count() >= 5
        page.get_by_role("button", name="Menü öffnen").click()
        menu = page.locator("#mobile-menu")
        menu.wait_for(state="visible", timeout=3000)
        assert menu.locator('section[id^="mobile-rubric-"]').count() == 4
        assert "Deep Talk" in menu.inner_text()
        assert "Krisenmodus" in menu.inner_text()
        page.keyboard.press("Escape")
        menu.wait_for(state="hidden", timeout=3000)

        page.goto(f"{url}/lounge/?rubrik=gespraech", wait_until="load")
        menu = page.locator("#mobile-menu")
        menu.wait_for(state="visible", timeout=3000)
        page.get_by_role("button", name="App durchsuchen").click()
        page.locator("#app-search-dialog").wait_for(state="visible", timeout=3000)
        page.keyboard.press("Escape")
        page.locator("#app-search-dialog").wait_for(state="hidden", timeout=3000)

        overflow = page.evaluate("document.documentElement.scrollWidth > window.innerWidth + 1")
        assert overflow is False
        context.close()
        browser.close()
