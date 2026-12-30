import urllib.error
import urllib.request
from datetime import timedelta
from email.message import Message
from io import BytesIO, StringIO
from pathlib import Path

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.core.management.base import CommandError
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from apps.accounts.models import User
from apps.pages.admin import InstagramConnectionAdminForm
from apps.pages.instagram import (
    InstagramClient,
    InstagramError,
    _process_image,
    sync_instagram,
    visible_instagram_posts,
)
from apps.pages.models import InstagramConnection, InstagramPost, LandingSettings

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def media_root(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    settings.INSTAGRAM_CACHE_STALE_DAYS = 7
    return tmp_path


def image_bytes(size=(320, 400), color=(180, 90, 40), fmt="JPEG", mode="RGB"):
    image = Image.new(mode, size, color)
    output = BytesIO()
    image.save(output, format=fmt)
    return output.getvalue()


def media_item(
    instagram_id,
    timestamp,
    *,
    media_type="IMAGE",
    image_url=None,
    caption="Ein Beitrag",
    permalink=None,
    thumbnail_url=None,
    children=None,
):
    item = {
        "id": instagram_id,
        "media_type": media_type,
        "caption": caption,
        "permalink": permalink or f"https://www.instagram.com/p/{instagram_id}/",
        "timestamp": timestamp.isoformat(),
    }
    if image_url is not None:
        item["media_url"] = image_url
    if thumbnail_url is not None:
        item["thumbnail_url"] = thumbnail_url
    if children is not None:
        item["children"] = {"data": children}
    return item


class FakeClient:
    def __init__(self, media, images=None, refresh=("new-token", 5184000)):
        self.media = media
        self.images = images or {}
        self.refresh = refresh
        self.refresh_calls = []
        self.fetch_tokens = []
        self.downloaded = []

    def refresh_token(self, token):
        self.refresh_calls.append(token)
        if isinstance(self.refresh, Exception):
            raise self.refresh
        return self.refresh

    def fetch_media(self, token):
        self.fetch_tokens.append(token)
        if isinstance(self.media, Exception):
            raise self.media
        return self.media

    def download_media(self, url):
        self.downloaded.append(url)
        value = self.images.get(url)
        if isinstance(value, Exception):
            raise value
        if value is None:
            raise AssertionError(f"Unerwartete Bild-URL: {url}")
        return value


def make_connection(*, enabled=True, token="secret-token", expires_days=60, instagram_user_id=""):
    connection = InstagramConnection.load()
    connection.is_enabled = enabled
    connection.access_token = token
    connection.instagram_user_id = instagram_user_id
    connection.token_expires_at = timezone.now() + timedelta(days=expires_days)
    connection.last_success_at = None
    connection.last_error = ""
    connection.save()
    return connection


def make_post(instagram_id, posted_at, *, caption="", is_visible=True, alt_text=""):
    upload = SimpleUploadedFile(
        f"{instagram_id}.webp",
        image_bytes(size=(80, 100), fmt="WEBP"),
        content_type="image/webp",
    )
    return InstagramPost.objects.create(
        instagram_id=instagram_id,
        media_type=InstagramPost.MEDIA_TYPE_IMAGE,
        caption_excerpt=caption,
        permalink=f"https://www.instagram.com/p/{instagram_id}/",
        posted_at=posted_at,
        image=upload,
        alt_text=alt_text,
        is_visible=is_visible,
        fetched_at=timezone.now(),
    )


def test_sync_imports_latest_three_prunes_old_and_preserves_overrides(media_root):
    connection = make_connection()
    now = timezone.now()
    media = [
        media_item("old", now - timedelta(days=5), image_url="https://cdn.example/old.jpg"),
        media_item("newest", now - timedelta(days=1), image_url="https://cdn.example/newest.jpg"),
        media_item(
            "middle",
            now - timedelta(days=2),
            image_url="https://cdn.example/middle.jpg",
            caption="x" * 300,
        ),
        media_item("newer", now - timedelta(days=3), image_url="https://cdn.example/newer.jpg"),
    ]
    images = {
        "https://cdn.example/newest.jpg": image_bytes(size=(1600, 1000)),
        "https://cdn.example/middle.jpg": image_bytes(fmt="PNG", mode="RGBA"),
        "https://cdn.example/newer.jpg": image_bytes(),
    }
    client = FakeClient(media, images)

    result = sync_instagram(connection, client=client)

    assert result.processed == 3
    assert result.removed == 0
    assert set(InstagramPost.objects.values_list("instagram_id", flat=True)) == {
        "newest",
        "middle",
        "newer",
    }
    assert "https://cdn.example/old.jpg" not in client.downloaded
    assert len(client.downloaded) == 3
    connection.refresh_from_db()
    assert connection.last_success_at is not None
    assert connection.last_error == ""

    newest = InstagramPost.objects.get(instagram_id="newest")
    with Image.open(newest.image.path) as stored:
        assert stored.format == "WEBP"
        assert stored.width == 1200
        assert stored.height == 750
    middle = InstagramPost.objects.get(instagram_id="middle")
    assert len(middle.caption_excerpt) <= 180
    assert middle.caption_excerpt.endswith("…")
    assert Path(newest.image.path).is_file()
    assert Path(middle.image.path).is_file()

    newest.is_visible = False
    newest.alt_text = "Eigener Alt-Text"
    newest.save(update_fields=["is_visible", "alt_text"])
    newest_path = newest.image.path

    next_media = [
        media_item("newest", now, image_url="https://cdn.example/newest.jpg"),
        media_item("middle", now - timedelta(hours=1), image_url="https://cdn.example/middle.jpg"),
        media_item("fresh", now - timedelta(hours=2), image_url="https://cdn.example/fresh.jpg"),
    ]
    next_client = FakeClient(
        next_media,
        {"https://cdn.example/fresh.jpg": image_bytes()},
    )

    result = sync_instagram(connection, client=next_client)

    assert result.processed == 3
    assert result.removed == 1
    assert next_client.downloaded == ["https://cdn.example/fresh.jpg"]
    assert set(InstagramPost.objects.values_list("instagram_id", flat=True)) == {
        "newest",
        "middle",
        "fresh",
    }
    newest.refresh_from_db()
    assert newest.is_visible is False
    assert newest.alt_text == "Eigener Alt-Text"
    assert Path(newest_path).is_file()
    assert not InstagramPost.objects.filter(instagram_id="newer").exists()


def test_sync_uses_carousel_image_and_video_thumbnail():
    connection = make_connection()
    now = timezone.now()
    media = [
        media_item(
            "carousel",
            now,
            media_type="CAROUSEL_ALBUM",
            children=[
                {"media_type": "VIDEO", "media_url": "https://cdn.example/video.mp4"},
                {"media_type": "IMAGE", "media_url": "https://cdn.example/slide.jpg"},
            ],
        ),
        media_item(
            "reel",
            now - timedelta(hours=1),
            media_type="VIDEO",
            thumbnail_url="https://cdn.example/thumb.jpg",
        ),
        media_item(
            "unsupported",
            now - timedelta(hours=2),
            media_type="VIDEO",
        ),
        media_item(
            "second",
            now - timedelta(hours=3),
            image_url="https://cdn.example/second.jpg",
        ),
        media_item(
            "third",
            now - timedelta(hours=4),
            image_url="https://cdn.example/third.jpg",
        ),
    ]
    images = {
        "https://cdn.example/slide.jpg": image_bytes(),
        "https://cdn.example/thumb.jpg": image_bytes(),
        "https://cdn.example/second.jpg": image_bytes(),
        "https://cdn.example/third.jpg": image_bytes(),
    }
    client = FakeClient(media, images)

    result = sync_instagram(connection, client=client)

    assert result.processed == 3
    assert client.downloaded == [
        "https://cdn.example/slide.jpg",
        "https://cdn.example/thumb.jpg",
        "https://cdn.example/second.jpg",
    ]
    carousel = InstagramPost.objects.get(instagram_id="carousel")
    assert carousel.media_type == InstagramPost.MEDIA_TYPE_CAROUSEL
    assert carousel.get_media_type_display() == "Karussell"
    reel = InstagramPost.objects.get(instagram_id="reel")
    assert reel.get_media_type_display() == "Video/Reel"


def test_sync_refreshes_expiring_token_and_uses_new_token():
    connection = make_connection(expires_days=5)
    client = FakeClient(
        [media_item("one", timezone.now(), image_url="https://cdn.example/one.jpg")],
        {"https://cdn.example/one.jpg": image_bytes()},
        refresh=("fresh-token", 3600),
    )

    result = sync_instagram(connection, client=client)

    assert result.token_refreshed is True
    assert client.refresh_calls == ["secret-token"]
    assert client.fetch_tokens == ["fresh-token"]
    connection.refresh_from_db()
    assert connection.access_token == "fresh-token"
    assert connection.token_expires_at > timezone.now() + timedelta(minutes=50)


def test_sync_graph_mode_uses_user_id_and_does_not_refresh(monkeypatch):
    connection = make_connection(
        token="EAAY-system-user-token",
        expires_days=5,
        instagram_user_id="17841467304059839",
    )
    fake = FakeClient(
        [
            media_item(
                "one",
                timezone.now(),
                media_type="VIDEO",
                thumbnail_url="https://cdn.example/thumb.jpg",
            )
        ],
        {"https://cdn.example/thumb.jpg": image_bytes()},
    )
    captured = {}

    def factory(**kwargs):
        captured.update(kwargs)
        return fake

    monkeypatch.setattr("apps.pages.instagram.InstagramClient", factory)

    result = sync_instagram(connection)

    assert result.processed == 1
    assert result.token_refreshed is False
    assert captured == {"instagram_user_id": "17841467304059839"}
    assert fake.refresh_calls == []
    assert fake.fetch_tokens == ["EAAY-system-user-token"]


def test_client_graph_mode_uses_facebook_endpoint(monkeypatch):
    calls = []

    def fake_urlopen(request, timeout):
        calls.append(request.full_url)
        return DummyResponse(b'{"data": [{"id": "one", "media_type": "VIDEO"}]}')

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    client = InstagramClient(instagram_user_id="17841467304059839")

    assert client.fetch_media("system-user-token") == [{"id": "one", "media_type": "VIDEO"}]
    assert "https://graph.facebook.com/v27.0/17841467304059839/media" in calls[0]
    assert "system-user-token" in calls[0]


def test_sync_does_not_refresh_token_when_far_from_expiry():
    connection = make_connection(expires_days=30)
    client = FakeClient(
        [media_item("one", timezone.now(), image_url="https://cdn.example/one.jpg")],
        {"https://cdn.example/one.jpg": image_bytes()},
    )

    result = sync_instagram(connection, client=client)

    assert result.token_refreshed is False
    assert client.refresh_calls == []
    assert client.fetch_tokens == ["secret-token"]


def test_sync_failure_keeps_existing_posts_and_redacts_token():
    connection = make_connection()
    now = timezone.now()
    sync_instagram(
        connection,
        client=FakeClient(
            [media_item("one", now, image_url="https://cdn.example/one.jpg")],
            {"https://cdn.example/one.jpg": image_bytes()},
        ),
    )
    connection.refresh_from_db()
    previous_success = connection.last_success_at
    failing_client = FakeClient(
        InstagramError("Medienabruf: HTTP 500 für access_token=secret-token.")
    )

    with pytest.raises(InstagramError):
        sync_instagram(connection, client=failing_client)

    assert InstagramPost.objects.filter(instagram_id="one").exists()
    connection.refresh_from_db()
    assert connection.last_success_at == previous_success
    assert "secret-token" not in connection.last_error
    assert "[REDACTED]" in connection.last_error


def test_sync_download_error_does_not_replace_existing_posts():
    connection = make_connection()
    now = timezone.now()
    sync_instagram(
        connection,
        client=FakeClient(
            [media_item("one", now, image_url="https://cdn.example/one.jpg")],
            {"https://cdn.example/one.jpg": image_bytes()},
        ),
    )
    client = FakeClient(
        [media_item("two", now, image_url="https://cdn.example/two.jpg")],
        {"https://cdn.example/two.jpg": InstagramError("Bilddownload: HTTP 404.")},
    )

    with pytest.raises(InstagramError):
        sync_instagram(connection, client=client)

    assert list(InstagramPost.objects.values_list("instagram_id", flat=True)) == ["one"]


def test_invalid_image_is_rejected_before_store():
    connection = make_connection()
    client = FakeClient(
        [media_item("broken", timezone.now(), image_url="https://cdn.example/broken.jpg")],
        {"https://cdn.example/broken.jpg": b"kein bild"},
    )

    with pytest.raises(InstagramError):
        sync_instagram(connection, client=client)

    assert not InstagramPost.objects.exists()
    with pytest.raises(InstagramError):
        _process_image(b"kein bild")


def test_sync_skips_when_disabled_or_unconfigured():
    connection = make_connection(enabled=False)
    client = FakeClient([])
    assert sync_instagram(connection, client=client).skipped is True
    assert client.fetch_tokens == []

    connection.is_enabled = True
    connection.access_token = ""
    connection.save()
    assert sync_instagram(connection, client=client).skipped is True
    assert client.fetch_tokens == []


def test_sync_command_reports_success_skip_and_errors(monkeypatch):
    out = StringIO()
    call_command("sync_instagram", stdout=out)
    assert "übersprungen" in out.getvalue()

    connection = make_connection()
    fake = FakeClient(
        [media_item("one", timezone.now(), image_url="https://cdn.example/one.jpg")],
        {"https://cdn.example/one.jpg": image_bytes()},
    )
    monkeypatch.setattr("apps.pages.instagram.InstagramClient", lambda **kwargs: fake)
    out = StringIO()
    call_command("sync_instagram", stdout=out)
    assert "1 Instagram-Beiträge aktualisiert" in out.getvalue()

    connection.refresh_from_db()
    assert connection.last_success_at is not None
    monkeypatch.setattr(
        "apps.pages.management.commands.sync_instagram.sync_instagram",
        lambda: (_ for _ in ()).throw(InstagramError("Medienabruf: HTTP 500.")),
    )
    with pytest.raises(CommandError, match="HTTP 500"):
        call_command("sync_instagram", stdout=StringIO())


def test_visible_posts_respects_freshness_visibility_and_enabled():
    connection = make_connection(enabled=False)
    now = timezone.now()
    hidden = make_post("hidden", now, is_visible=False)
    make_post("visible", now - timedelta(hours=1))
    connection.last_success_at = now
    connection.save()
    assert visible_instagram_posts(now=now) == []
    assert hidden.is_visible is False

    connection.is_enabled = True
    connection.save()
    assert [post.instagram_id for post in visible_instagram_posts(now=now)] == ["visible"]
    assert visible_instagram_posts(now=now + timedelta(days=8)) == []


class DummyResponse:
    def __init__(self, body, content_type="application/json"):
        self.body = body
        self.headers = Message()
        self.headers["Content-Type"] = content_type

    def read(self, size=-1):
        if size < 0:
            return self.body
        return self.body[:size]

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


def test_client_fetch_refresh_download_and_safe_errors(monkeypatch):
    calls = []

    def fake_urlopen(request, timeout):
        calls.append(request.full_url)
        if "refresh_access_token" in request.full_url:
            return DummyResponse(b'{"access_token": "new-token", "expires_in": 5184000}')
        if "graph.instagram.com" in request.full_url:
            return DummyResponse(b'{"data": [{"id": "one", "media_type": "IMAGE"}]}')
        return DummyResponse(image_bytes(), content_type="image/jpeg")

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    client = InstagramClient()

    assert client.fetch_media("secret-token") == [{"id": "one", "media_type": "IMAGE"}]
    assert client.refresh_token("secret-token") == ("new-token", 5184000)
    assert client.download_media("https://cdn.example/one.jpg").startswith(b"\xff\xd8")
    assert "v27.0/me/media" in calls[0]
    assert all("secret-token" in url or "cdn.example" in url for url in calls)

    with pytest.raises(InstagramError):
        client.download_media("http://cdn.example/one.jpg")
    with pytest.raises(InstagramError):
        client.download_media("https://127.0.0.1/one.jpg")

    def http_error(request, timeout):
        raise urllib.error.HTTPError(request.full_url, 401, "Unauthorized", {}, None)

    monkeypatch.setattr(urllib.request, "urlopen", http_error)
    with pytest.raises(InstagramError) as exc:
        client.fetch_media("secret-token")
    assert "HTTP 401" in str(exc.value)
    assert "secret-token" not in str(exc.value)

    def http_error_with_body(request, timeout):
        body = BytesIO(
            b'{"error": {"message": "Invalid OAuth access token '
            b'(access_token=secret-token)", "code": 190, "error_subcode": 463}}'
        )
        raise urllib.error.HTTPError(request.full_url, 400, "Bad Request", Message(), body)

    monkeypatch.setattr(urllib.request, "urlopen", http_error_with_body)
    with pytest.raises(InstagramError) as exc:
        client.fetch_media("secret-token")
    message = str(exc.value)
    assert "HTTP 400" in message
    assert "Invalid OAuth access token" in message
    assert "Code 190/463" in message
    assert "secret-token" not in message
    assert "[REDACTED]" in message


def test_client_rejects_non_image_content(monkeypatch):
    monkeypatch.setattr(
        urllib.request,
        "urlopen",
        lambda request, timeout: DummyResponse(b"<html></html>", content_type="text/html"),
    )
    with pytest.raises(InstagramError):
        InstagramClient().download_media("https://cdn.example/one.jpg")


def test_landing_shows_local_instagram_cards_only_when_fresh_and_enabled(client):
    connection = make_connection()
    now = timezone.now()
    landing = LandingSettings.load()
    assert landing.instagram_title == "Einblicke von Instagram"
    assert landing.instagram_profile_url == "https://www.instagram.com/clubzweisam/"
    assert connection.account_username == "clubzweisam"
    for index in range(3):
        make_post(
            f"post{index}",
            now - timedelta(hours=index + 1),
            caption=("<script>alert('x')</script>" if index == 0 else f"Beschreibung {index}"),
            alt_text="Eigener Alt-Text" if index == 0 else "",
        )
    connection.last_success_at = now
    connection.save()

    response = client.get(reverse("clubroom:home"))
    content = response.content.decode()
    assert response.status_code == 200
    assert "Einblicke von Instagram" in content
    assert "https://www.instagram.com/clubzweisam/" in content
    assert content.count("Auf Instagram ansehen") == 3
    assert "lg:grid-cols-3" in content
    assert "/media/pages/instagram/" in content
    assert "Eigener Alt-Text" in content
    assert "Vorschau des Instagram-Beitrags vom" in content
    assert "&lt;script&gt;alert(&#x27;x&#x27;)&lt;/script&gt;" in content
    assert "<script>alert('x')</script>" not in content
    assert 'rel="noopener noreferrer"' in content
    assert "instagram.com/embed" not in content
    assert "cdninstagram" not in content

    connection.is_enabled = False
    connection.save()
    assert "Einblicke von Instagram" not in client.get(reverse("clubroom:home")).content.decode()

    connection.is_enabled = True
    connection.last_success_at = now - timedelta(days=8)
    connection.save()
    assert "Einblicke von Instagram" not in client.get(reverse("clubroom:home")).content.decode()


def test_landing_hides_empty_section_and_authenticated_users_do_not_see_it(client):
    make_connection()
    content = client.get(reverse("clubroom:home")).content.decode()
    assert "Einblicke von Instagram" not in content

    make_post("one", timezone.now())
    connection = InstagramConnection.load()
    connection.last_success_at = timezone.now()
    connection.save()
    make_post("two", timezone.now() - timedelta(hours=1))
    content = client.get(reverse("clubroom:home")).content.decode()
    assert content.count("Auf Instagram ansehen") == 2
    assert "max-w-2xl" in content

    user = User.objects.create_user(
        username="insta-user",
        email="insta@example.com",
        password="sehr-geheim-1234",
    )
    client.force_login(user)
    content = client.get(reverse("clubroom:home")).content.decode()
    assert "Einblicke von Instagram" not in content


def test_instagram_media_is_served_with_webp_content_type(client):
    post = make_post("media", timezone.now())
    response = client.get(post.image.url)
    assert response.status_code == 200
    assert response["Content-Type"] == "image/webp"
    assert response["Cache-Control"] == "public, max-age=86400"
    assert client.get("/media/pages/instagram/fehlt.webp").status_code == 404


def test_admin_masks_token_and_privacy_page_mentions_instagram(client):
    connection = make_connection(token="sehr-geheimes-token")
    superuser = User.objects.create_superuser(
        username="root", email="root@example.com", password="sehr-geheim-1234"
    )
    client.force_login(superuser)
    response = client.get(reverse("admin:pages_instagramconnection_change", args=[connection.pk]))
    content = response.content.decode()
    assert response.status_code == 200
    assert "sehr-geheimes-token" not in content
    assert "Token gespeichert" in content
    assert ">Ja<" in content
    assert "Datenstand" in content
    assert "Noch kein erfolgreicher Sync" in content

    connection.last_success_at = timezone.now() - timedelta(days=8)
    connection.save()
    content = client.get(
        reverse("admin:pages_instagramconnection_change", args=[connection.pk])
    ).content.decode()
    assert "Veraltet – Sektion ausgeblendet" in content

    form = InstagramConnectionAdminForm(
        data={
            "is_enabled": "on",
            "account_username": "clubzweisam",
            "instagram_user_id": "17841467304059839",
            "access_token": "",
            "token_expires_at": "2030-01-01 12:00:00",
            "last_attempt_at": "",
            "last_success_at": "",
            "last_error": "",
        },
        instance=connection,
    )
    assert form.is_valid(), form.errors
    assert form.cleaned_data["access_token"] == "sehr-geheimes-token"
    assert form.cleaned_data["instagram_user_id"] == "17841467304059839"

    privacy = client.get(reverse("pages:detail", kwargs={"slug": "datenschutz"})).content.decode()
    assert "12. Instagram-Beiträge auf der Startseite" in privacy
    assert "keine Daten der Besucher:innen" in privacy
