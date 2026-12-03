import csv
import hashlib
import logging
import secrets
from datetime import timedelta

from django.conf import settings
from django.core import signing
from django.core.mail import send_mail
from django.urls import reverse
from django.utils import timezone

from apps.waitlist.constants import CONSENT_TEXT, CONSENT_VERSION
from apps.waitlist.models import WaitlistEntry

logger = logging.getLogger(__name__)

UNSUBSCRIBE_SALT = "club-zweisam.waitlist.unsubscribe"
CSV_HEADER = (
    "E-Mail",
    "Name",
    "Nachricht",
    "Status",
    "Eingetragen am",
    "Bestätigt am",
    "Abgemeldet am",
    "Consent-Version",
    "Consent-Zeitpunkt",
    "IP",
    "User-Agent",
    "Plattform informiert am",
    "Launch informiert am",
)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def client_ip(request) -> str:
    forwarded = (request.META.get("HTTP_X_FORWARDED_FOR") or "").strip()
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR") or "unknown"


def mask_email(email: str) -> str:
    local, _, domain = email.partition("@")
    if not domain:
        return "***"
    visible = local[:2] if len(local) > 2 else local[:1]
    return f"{visible}{'*' * max(1, len(local) - len(visible))}@{domain}"


def absolute_url(url_name: str, **kwargs) -> str:
    path = reverse(url_name, kwargs=kwargs)
    return f"{settings.PORTAL_BASE_URL.rstrip('/')}{path}"


def make_unsubscribe_token(entry: WaitlistEntry) -> str:
    return signing.dumps({"id": entry.pk}, salt=UNSUBSCRIBE_SALT)


def load_unsubscribe_entry(token: str) -> WaitlistEntry | None:
    try:
        payload = signing.loads(token, salt=UNSUBSCRIBE_SALT)
        return WaitlistEntry.objects.filter(pk=payload.get("id")).first()
    except (signing.BadSignature, TypeError, ValueError):
        return None


def send_confirmation(entry: WaitlistEntry) -> None:
    token = secrets.token_urlsafe(32)
    entry.confirmation_token_hash = hash_token(token)
    entry.confirmation_expires_at = timezone.now() + timedelta(
        days=settings.WAITLIST_TOKEN_TTL_DAYS
    )
    entry.last_confirmation_sent_at = timezone.now()
    entry.save(
        update_fields=[
            "confirmation_token_hash",
            "confirmation_expires_at",
            "last_confirmation_sent_at",
            "updated_at",
        ]
    )
    confirm_url = absolute_url("waitlist:confirm", token=token)
    privacy_url = absolute_url("pages:detail", slug="datenschutz")
    send_mail(
        "Bitte bestätige deine Warteliste-Anmeldung – Club Zweisam",
        (
            f"Hallo {entry.name},\n\n"
            "bitte bestätige mit einem Klick auf den folgenden Link, dass du "
            "informiert werden möchtest, sobald Club Zweisam freigeschaltet ist:\n\n"
            f"{confirm_url}\n\n"
            f"Der Link ist {settings.WAITLIST_TOKEN_TTL_DAYS} Tage gültig.\n\n"
            "Ohne deine Bestätigung nehmen wir dich nicht in die Warteliste auf. "
            "Falls du dich nicht eingetragen hast, kannst du diese E-Mail ignorieren.\n\n"
            f"Datenschutz: {privacy_url}\n\n"
            "Herzliche Grüße\nClub Zweisam"
        ),
        None,
        [entry.email],
    )


def register_interest(
    *,
    email: str,
    name: str,
    message: str = "",
    request=None,
    source: str = WaitlistEntry.SOURCE_LANDING,
) -> tuple[WaitlistEntry, str]:
    email = email.strip().lower()
    entry = WaitlistEntry.objects.filter(email=email).first()
    if entry and entry.status == WaitlistEntry.STATUS_CONFIRMED:
        return entry, "confirmed"
    now = timezone.now()
    if entry is None:
        entry = WaitlistEntry(email=email)
    entry.name = name.strip()
    entry.message = (message or "").strip()
    entry.status = WaitlistEntry.STATUS_PENDING
    entry.consent_at = now
    entry.consent_version = CONSENT_VERSION
    entry.consent_text = CONSENT_TEXT
    if request is not None:
        entry.consent_ip = client_ip(request)
        entry.consent_user_agent = (request.META.get("HTTP_USER_AGENT") or "")[:1000]
    entry.source = source
    entry.confirmed_at = None
    entry.unsubscribed_at = None
    entry.save()
    send_confirmation(entry)
    return entry, "pending"


def notify_platform(entry: WaitlistEntry) -> bool:
    recipient = (settings.WAITLIST_NOTIFICATION_EMAIL or "").strip()
    if not recipient:
        return False
    try:
        send_mail(
            "Neue bestätigte Wartelisten-Anmeldung – Club Zweisam",
            (
                "Eine neue Wartelisten-Anmeldung wurde bestätigt.\n\n"
                f"Name: {entry.name}\n"
                f"E-Mail: {entry.email}\n"
                f"Nachricht: {entry.message or '–'}\n"
                f"Bestätigt am: {timezone.localtime(entry.confirmed_at):%d.%m.%Y %H:%M}\n"
            ),
            None,
            [recipient],
        )
    except Exception:
        logger.exception("Wartelisten-Info-Mail konnte nicht gesendet werden")
        return False
    entry.platform_notified_at = timezone.now()
    entry.save(update_fields=["platform_notified_at", "updated_at"])
    return True


def confirm_entry(entry: WaitlistEntry, token: str) -> str:
    if entry.status == WaitlistEntry.STATUS_CONFIRMED:
        return "confirmed"
    if entry.status != WaitlistEntry.STATUS_PENDING:
        return "invalid"
    if not entry.confirmation_token_hash or not secrets.compare_digest(
        entry.confirmation_token_hash, hash_token(token)
    ):
        return "invalid"
    if entry.confirmation_expires_at is None or entry.confirmation_expires_at <= timezone.now():
        return "expired"
    entry.status = WaitlistEntry.STATUS_CONFIRMED
    entry.confirmed_at = timezone.now()
    entry.confirmation_token_hash = ""
    entry.confirmation_expires_at = None
    entry.save(
        update_fields=[
            "status",
            "confirmed_at",
            "confirmation_token_hash",
            "confirmation_expires_at",
            "updated_at",
        ]
    )
    notify_platform(entry)
    return "confirmed"


def unsubscribe_entry(entry: WaitlistEntry) -> None:
    entry.status = WaitlistEntry.STATUS_UNSUBSCRIBED
    entry.unsubscribed_at = timezone.now()
    entry.confirmation_token_hash = ""
    entry.confirmation_expires_at = None
    entry.save(
        update_fields=[
            "status",
            "unsubscribed_at",
            "confirmation_token_hash",
            "confirmation_expires_at",
            "updated_at",
        ]
    )


def send_launch_emails() -> dict[str, int]:
    entries = WaitlistEntry.objects.filter(
        status=WaitlistEntry.STATUS_CONFIRMED,
        launch_notified_at__isnull=True,
    ).order_by("id")
    total = entries.count()
    sent = 0
    failed = 0
    registration_url = absolute_url("accounts:register")
    login_url = absolute_url("accounts:login")
    for entry in entries:
        unsubscribe_url = absolute_url("waitlist:unsubscribe", token=make_unsubscribe_token(entry))
        try:
            send_mail(
                "Club Zweisam ist freigeschaltet",
                (
                    f"Hallo {entry.name},\n\n"
                    "Club Zweisam ist jetzt für die Öffentlichkeit freigeschaltet. "
                    "Du kannst dich ab sofort registrieren:\n\n"
                    f"{registration_url}\n\n"
                    "Bereits registrierte Testnutzer können sich wie gewohnt anmelden:\n"
                    f"{login_url}\n\n"
                    f"Abmelden: {unsubscribe_url}\n\n"
                    "Herzliche Grüße\nClub Zweisam"
                ),
                None,
                [entry.email],
            )
        except Exception:
            logger.exception("Launch-Mail konnte nicht gesendet werden")
            failed += 1
            continue
        entry.launch_notified_at = timezone.now()
        entry.save(update_fields=["launch_notified_at", "updated_at"])
        sent += 1
    return {"sent": sent, "failed": failed, "remaining": total - sent - failed}


def purge_pending_entries(days: int | None = None) -> int:
    days = days if days is not None else settings.WAITLIST_PENDING_RETENTION_DAYS
    cutoff = timezone.now() - timedelta(days=days)
    deleted, _ = WaitlistEntry.objects.filter(
        status=WaitlistEntry.STATUS_PENDING, created_at__lt=cutoff
    ).delete()
    return deleted


def _safe_csv_value(value) -> str:
    text = "" if value is None else str(value)
    if text.startswith(("=", "+", "-", "@")):
        return "'" + text
    return text


def csv_rows(entries) -> list[list[str]]:
    rows = []
    for entry in entries:
        rows.append(
            [
                _safe_csv_value(entry.email),
                _safe_csv_value(entry.name),
                _safe_csv_value(entry.message),
                entry.get_status_display(),
                entry.created_at.isoformat(),
                entry.confirmed_at.isoformat() if entry.confirmed_at else "",
                entry.unsubscribed_at.isoformat() if entry.unsubscribed_at else "",
                _safe_csv_value(entry.consent_version),
                entry.consent_at.isoformat() if entry.consent_at else "",
                _safe_csv_value(entry.consent_ip),
                _safe_csv_value(entry.consent_user_agent),
                entry.platform_notified_at.isoformat() if entry.platform_notified_at else "",
                entry.launch_notified_at.isoformat() if entry.launch_notified_at else "",
            ]
        )
    return rows


def write_csv(response, entries) -> None:
    response.write("\ufeff")
    writer = csv.writer(response, delimiter=";")
    writer.writerow(CSV_HEADER)
    writer.writerows(csv_rows(entries))
