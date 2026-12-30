import ipaddress
import json
import logging
import re
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import UTC, timedelta
from io import BytesIO

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from PIL import Image, ImageOps, UnidentifiedImageError

from apps.pages.models import InstagramConnection, InstagramPost

logger = logging.getLogger(__name__)

REQUEST_TIMEOUT_SECONDS = 10
MAX_JSON_BYTES = 1024 * 1024
MAX_ERROR_BODY_BYTES = 4096
MAX_MEDIA_BYTES = 8 * 1024 * 1024
MAX_IMAGE_WIDTH = 1200
WEBP_QUALITY = 82
MEDIA_LIMIT = 12
SELECTED_POSTS = 3
TOKEN_REFRESH_WINDOW_DAYS = 14
CAPTION_MAX_LENGTH = 180
MAX_ERROR_LENGTH = 500

MEDIA_FIELDS = (
    "id,caption,media_type,media_url,thumbnail_url,permalink,timestamp,"
    "children{media_url,thumbnail_url,media_type}"
)
ALLOWED_MEDIA_TYPES = {
    InstagramPost.MEDIA_TYPE_IMAGE,
    InstagramPost.MEDIA_TYPE_CAROUSEL,
    InstagramPost.MEDIA_TYPE_VIDEO,
    InstagramPost.MEDIA_TYPE_REELS,
}
INSTAGRAM_PERMALINK_HOSTS = {"www.instagram.com", "instagram.com"}
INSTAGRAM_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
USER_AGENT = "ClubZweisam/1.0 (+https://club-zweisam.de)"


class InstagramError(RuntimeError):
    pass


@dataclass(frozen=True)
class SyncResult:
    processed: int = 0
    removed: int = 0
    token_refreshed: bool = False
    skipped: bool = False


class InstagramClient:
    def __init__(self, *, timeout=REQUEST_TIMEOUT_SECONDS, instagram_user_id=""):
        self.timeout = timeout
        self.base_url = settings.INSTAGRAM_API_BASE_URL.rstrip("/")
        self.graph_base_url = settings.INSTAGRAM_GRAPH_API_BASE_URL.rstrip("/")
        self.version = settings.INSTAGRAM_API_VERSION
        self.instagram_user_id = (instagram_user_id or "").strip()

    def _request(self, url, *, accept, operation):
        request = urllib.request.Request(
            url,
            headers={"Accept": accept, "User-Agent": USER_AGENT},
        )
        try:
            return urllib.request.urlopen(request, timeout=self.timeout)  # nosec B310
        except urllib.error.HTTPError as exc:
            detail = _http_error_detail(exc)
            secret = _access_token_from_url(url)
            message = f"{operation}: HTTP {exc.code}."
            if detail:
                message = (
                    f"{operation}: HTTP {exc.code} – " f"{_sanitize_error(detail, secret=secret)}."
                )
            raise InstagramError(message) from None
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise InstagramError(
                f"{operation}: Verbindung fehlgeschlagen ({type(exc).__name__})."
            ) from None

    def _get_json(self, url, *, operation):
        response = self._request(url, accept="application/json", operation=operation)
        with response:
            raw = response.read(MAX_JSON_BYTES + 1)
        if len(raw) > MAX_JSON_BYTES:
            raise InstagramError(f"{operation}: Antwort ist zu groß.")
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise InstagramError(f"{operation}: Antwort ist kein gültiges JSON.") from None
        if not isinstance(data, dict):
            raise InstagramError(f"{operation}: Antwort hat ein unerwartetes Format.")
        return data

    def refresh_token(self, token):
        query = urllib.parse.urlencode({"grant_type": "ig_refresh_token", "access_token": token})
        data = self._get_json(
            f"{self.base_url}/refresh_access_token?{query}",
            operation="Token-Erneuerung",
        )
        new_token = data.get("access_token")
        try:
            expires_in = int(data.get("expires_in"))
        except (TypeError, ValueError):
            expires_in = 0
        if not isinstance(new_token, str) or not new_token or expires_in <= 0:
            raise InstagramError("Token-Erneuerung: Antwort enthält kein gültiges Token.")
        return new_token, expires_in

    def fetch_media(self, token):
        query = urllib.parse.urlencode(
            {"fields": MEDIA_FIELDS, "limit": MEDIA_LIMIT, "access_token": token}
        )
        if self.instagram_user_id:
            url = f"{self.graph_base_url}/{self.version}/" f"{self.instagram_user_id}/media?{query}"
        else:
            url = f"{self.base_url}/{self.version}/me/media?{query}"
        data = self._get_json(url, operation="Medienabruf")
        media = data.get("data")
        if not isinstance(media, list):
            raise InstagramError("Medienabruf: Antwort enthält keine Beitragsliste.")
        return media

    def download_media(self, url):
        _validate_remote_media_url(url)
        response = self._request(url, accept="image/*", operation="Bilddownload")
        with response:
            content_type = response.headers.get_content_type()
            if not content_type.startswith("image/"):
                raise InstagramError("Bilddownload: Antwort ist kein Bild.")
            content_length = response.headers.get("Content-Length")
            if content_length:
                try:
                    if int(content_length) > MAX_MEDIA_BYTES:
                        raise InstagramError("Bilddownload: Bild ist zu groß.")
                except ValueError:
                    pass
            raw = response.read(MAX_MEDIA_BYTES + 1)
        if len(raw) > MAX_MEDIA_BYTES:
            raise InstagramError("Bilddownload: Bild ist zu groß.")
        if not raw:
            raise InstagramError("Bilddownload: Bild ist leer.")
        return raw


def _validate_remote_media_url(url):
    if not isinstance(url, str):
        raise InstagramError("Bilddownload: ungültige Bild-URL.")
    parsed = urllib.parse.urlparse(url)
    hostname = (parsed.hostname or "").lower()
    if (
        parsed.scheme != "https"
        or not hostname
        or parsed.username
        or parsed.password
        or parsed.port not in (None, 443)
    ):
        raise InstagramError("Bilddownload: ungültige Bild-URL.")
    if hostname == "localhost" or hostname.endswith(".localhost"):
        raise InstagramError("Bilddownload: ungültige Bild-URL.")
    try:
        address = ipaddress.ip_address(hostname)
    except ValueError:
        return
    if (
        address.is_private
        or address.is_loopback
        or address.is_link_local
        or address.is_multicast
        or address.is_reserved
        or address.is_unspecified
    ):
        raise InstagramError("Bilddownload: ungültige Bild-URL.")


def _valid_permalink(value):
    if not isinstance(value, str):
        return None
    parsed = urllib.parse.urlparse(value)
    if (
        parsed.scheme != "https"
        or (parsed.hostname or "").lower() not in INSTAGRAM_PERMALINK_HOSTS
        or parsed.username
        or parsed.password
        or parsed.port not in (None, 443)
    ):
        return None
    return value


def _parse_posted_at(value):
    if not isinstance(value, str) or not value:
        return None
    posted_at = parse_datetime(value)
    if posted_at is None:
        return None
    if timezone.is_naive(posted_at):
        posted_at = posted_at.replace(tzinfo=UTC)
    return posted_at


def _caption_excerpt(caption):
    if not isinstance(caption, str):
        return ""
    text = re.sub(r"\s+", " ", caption).strip()
    if len(text) <= CAPTION_MAX_LENGTH:
        return text
    return f"{text[: CAPTION_MAX_LENGTH - 1].rstrip()}…"


def _image_url_for_media(media):
    media_type = str(media.get("media_type") or "").upper()
    if media_type in {InstagramPost.MEDIA_TYPE_VIDEO, InstagramPost.MEDIA_TYPE_REELS}:
        thumbnail = media.get("thumbnail_url")
        return media_type, thumbnail if isinstance(thumbnail, str) else None
    if media_type == InstagramPost.MEDIA_TYPE_IMAGE:
        media_url = media.get("media_url")
        return media_type, media_url if isinstance(media_url, str) else None
    if media_type == InstagramPost.MEDIA_TYPE_CAROUSEL:
        children = media.get("children")
        child_items = children.get("data") if isinstance(children, dict) else None
        if isinstance(child_items, list):
            for child in child_items:
                if not isinstance(child, dict):
                    continue
                if str(child.get("media_type") or "").upper() != InstagramPost.MEDIA_TYPE_IMAGE:
                    continue
                media_url = child.get("media_url")
                if isinstance(media_url, str) and media_url:
                    return media_type, media_url
        return media_type, None
    return media_type, None


def _select_media(media_items):
    candidates = []
    seen_ids = set()
    for media in media_items:
        if not isinstance(media, dict):
            continue
        instagram_id = media.get("id")
        if not isinstance(instagram_id, str) or not INSTAGRAM_ID_PATTERN.match(instagram_id):
            continue
        if instagram_id in seen_ids:
            continue
        media_type, image_url = _image_url_for_media(media)
        if media_type not in ALLOWED_MEDIA_TYPES or not image_url:
            continue
        permalink = _valid_permalink(media.get("permalink"))
        posted_at = _parse_posted_at(media.get("timestamp"))
        if permalink is None or posted_at is None:
            continue
        seen_ids.add(instagram_id)
        candidates.append(
            {
                "id": instagram_id,
                "media_type": media_type,
                "caption_excerpt": _caption_excerpt(media.get("caption")),
                "permalink": permalink,
                "posted_at": posted_at,
                "image_url": image_url,
            }
        )
    candidates.sort(key=lambda item: item["posted_at"], reverse=True)
    return candidates[:SELECTED_POSTS]


def _process_image(raw):
    try:
        with Image.open(BytesIO(raw)) as image:
            image.load()
            transposed = ImageOps.exif_transpose(image)
            if transposed.mode in {"RGBA", "LA"}:
                rgba = transposed.convert("RGBA")
                background = Image.new("RGB", rgba.size, (13, 11, 9))
                background.paste(rgba, mask=rgba.getchannel("A"))
                rgb = background
            else:
                rgb = transposed.convert("RGB")
            if rgb.width > MAX_IMAGE_WIDTH:
                height = max(1, round(rgb.height * MAX_IMAGE_WIDTH / rgb.width))
                rgb = rgb.resize((MAX_IMAGE_WIDTH, height), Image.Resampling.LANCZOS)
            output = BytesIO()
            rgb.save(output, format="WEBP", quality=WEBP_QUALITY, method=6)
            return output.getvalue()
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
        raise InstagramError("Bildverarbeitung: heruntergeladenes Bild ist ungültig.") from None


def _token_refresh_due(connection, now):
    if connection.instagram_user_id:
        return False
    return bool(
        connection.token_expires_at
        and connection.token_expires_at <= now + timedelta(days=TOKEN_REFRESH_WINDOW_DAYS)
    )


def _access_token_from_url(url):
    try:
        parsed = urllib.parse.urlparse(url)
        values = urllib.parse.parse_qs(parsed.query).get("access_token")
    except ValueError:
        return ""
    return values[0] if values else ""


def _http_error_detail(exc):
    try:
        raw = exc.read(MAX_ERROR_BODY_BYTES)
    except (OSError, ValueError, AttributeError):
        return ""
    if not raw:
        return ""
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return ""
    error = payload.get("error") if isinstance(payload, dict) else None
    if not isinstance(error, dict):
        return ""
    message = error.get("message")
    if not isinstance(message, str) or not message.strip():
        return ""
    detail = message.strip()
    code = error.get("code")
    subcode = error.get("error_subcode")
    if code is not None:
        detail = f"{detail} (Code {code}"
        if subcode is not None:
            detail = f"{detail}/{subcode}"
        detail = f"{detail})"
    return detail


def _sanitize_error(message, *, secret=""):
    text = str(message or "").strip()
    if secret:
        text = text.replace(secret, "[REDACTED]")
    text = re.sub(r"access_token=[^&\s]+", "access_token=[REDACTED]", text)
    if len(text) > MAX_ERROR_LENGTH:
        text = f"{text[: MAX_ERROR_LENGTH - 1]}…"
    return text


def _store_posts(prepared, existing, now):
    keep_ids = set()
    created_files = []
    stale_posts = []

    try:
        with transaction.atomic():
            for item, image_bytes in prepared:
                keep_ids.add(item["id"])
                post = existing.get(item["id"])
                is_new = post is None
                if is_new:
                    post = InstagramPost(
                        instagram_id=item["id"],
                        is_visible=True,
                        alt_text="",
                    )
                if image_bytes is not None:
                    if is_new:
                        final_name = f"pages/instagram/{item['id']}.webp"
                        if default_storage.exists(final_name):
                            default_storage.delete(final_name)
                    elif post.image:
                        post.image.delete(save=False)
                    post.image.save(f"{item['id']}.webp", ContentFile(image_bytes), save=False)
                    if is_new:
                        created_files.append(post.image.name)
                post.media_type = item["media_type"]
                post.caption_excerpt = item["caption_excerpt"]
                post.permalink = item["permalink"]
                post.posted_at = item["posted_at"]
                post.fetched_at = now
                post.save()

            stale_posts = [
                post for instagram_id, post in existing.items() if instagram_id not in keep_ids
            ]
            for post in stale_posts:
                post.delete()
    except Exception:
        for name in created_files:
            try:
                default_storage.delete(name)
            except OSError:
                logger.warning("Instagram-Bilddatei konnte nicht aufgeräumt werden.")
        raise

    for post in stale_posts:
        if not post.image:
            continue
        try:
            post.image.delete(save=False)
        except OSError:
            logger.warning("Instagram-Bilddatei konnte nicht gelöscht werden.")

    return len(prepared), len(stale_posts)


def sync_instagram(connection=None, *, client=None):
    connection = connection or InstagramConnection.load()
    if not connection.is_enabled or not connection.access_token:
        return SyncResult(skipped=True)

    client = client or InstagramClient(instagram_user_id=connection.instagram_user_id)
    now = timezone.now()
    connection.last_attempt_at = now
    token_refreshed = False

    try:
        if _token_refresh_due(connection, now):
            new_token, expires_in = client.refresh_token(connection.access_token)
            connection.access_token = new_token
            connection.token_expires_at = now + timedelta(seconds=expires_in)
            token_refreshed = True
            connection.save(
                update_fields=[
                    "access_token",
                    "token_expires_at",
                    "last_attempt_at",
                ]
            )
        else:
            connection.save(update_fields=["last_attempt_at"])

        media = client.fetch_media(connection.access_token)
        selected = _select_media(media)
        existing = {post.instagram_id: post for post in InstagramPost.objects.all()}

        prepared = []
        for item in selected:
            post = existing.get(item["id"])
            needs_image = (
                post is None or not post.image or not post.image.storage.exists(post.image.name)
            )
            image_bytes = None
            if needs_image:
                raw = client.download_media(item["image_url"])
                image_bytes = _process_image(raw)
            prepared.append((item, image_bytes))

        processed, removed = _store_posts(prepared, existing, now)
    except InstagramError as exc:
        connection.last_attempt_at = now
        connection.last_error = _sanitize_error(str(exc))
        connection.save(update_fields=["last_attempt_at", "last_error"])
        raise
    except Exception as exc:
        logger.error("Instagram-Sync fehlgeschlagen (%s).", type(exc).__name__)
        connection.last_attempt_at = now
        connection.last_error = "Unerwarteter Fehler beim Instagram-Sync."
        connection.save(update_fields=["last_attempt_at", "last_error"])
        raise InstagramError("Unerwarteter Fehler beim Instagram-Sync.") from None

    connection.last_attempt_at = now
    connection.last_success_at = now
    connection.last_error = ""
    connection.save(update_fields=["last_attempt_at", "last_success_at", "last_error"])
    return SyncResult(
        processed=processed,
        removed=removed,
        token_refreshed=token_refreshed,
    )


def visible_instagram_posts(now=None):
    connection = InstagramConnection.load()
    if not connection.is_enabled or connection.last_success_at is None:
        return []
    now = now or timezone.now()
    stale_before = now - timedelta(days=settings.INSTAGRAM_CACHE_STALE_DAYS)
    if connection.last_success_at < stale_before:
        return []
    return list(
        InstagramPost.objects.filter(is_visible=True).order_by("-posted_at", "id")[:SELECTED_POSTS]
    )
