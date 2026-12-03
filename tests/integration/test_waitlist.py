import re
from datetime import timedelta

import pytest
from django.core import mail
from django.core.cache import cache
from django.core.management import call_command
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import User
from apps.waitlist.constants import CONSENT_TEXT, CONSENT_VERSION
from apps.waitlist.models import WaitlistEntry
from apps.waitlist.services import hash_token, mask_email

pytestmark = pytest.mark.django_db


def payload(email="interessent@example.org", name="Interessent", message="Hallo", consent="on"):
    return {
        "email": email,
        "name": name,
        "message": message,
        "consent": consent,
    }


def confirmation_path(body):
    match = re.search(r"https?://[^/]+(/interesse/bestaetigen/[^\s]+)", body)
    assert match is not None
    return match.group(1)


@override_settings(REGISTRATION_ENABLED=False, WAITLIST_RATE_LIMIT_SECONDS=0)
def test_registration_closed_redirects_to_waitlist(client):
    response = client.get(reverse("accounts:register"))
    assert response.status_code == 302
    assert response.url == reverse("waitlist:index")

    response = client.get("/accounts/signup/")
    assert response.status_code == 302
    assert response.url == reverse("waitlist:index")

    response = client.post(
        reverse("accounts:register"),
        {
            "username": "neu",
            "email": "neu@example.org",
            "password1": "sehr-geheim-1234",
            "password2": "sehr-geheim-1234",
            "age_confirmed": "on",
            "tos_accepted": "on",
        },
    )
    assert response.status_code == 302
    assert response.url == reverse("waitlist:index")
    assert User.objects.filter(username="neu").exists() is False


@override_settings(REGISTRATION_ENABLED=True)
def test_registration_remains_available_when_enabled(client):
    response = client.get(reverse("accounts:register"))
    assert response.status_code == 200


@override_settings(REGISTRATION_ENABLED=False, WAITLIST_RATE_LIMIT_SECONDS=0)
def test_waitlist_double_opt_in_and_notification(client):
    mail.outbox.clear()
    response = client.post(reverse("waitlist:index"), payload(), REMOTE_ADDR="10.1.2.3")
    assert response.status_code == 302
    assert response.url == reverse("waitlist:sent")

    entry = WaitlistEntry.objects.get(email="interessent@example.org")
    assert entry.status == WaitlistEntry.STATUS_PENDING
    assert entry.name == "Interessent"
    assert entry.message == "Hallo"
    assert entry.consent_text == CONSENT_TEXT
    assert entry.consent_version == CONSENT_VERSION
    assert entry.consent_ip == "10.1.2.3"
    assert entry.confirmation_token_hash
    assert entry.confirmation_expires_at is not None
    assert len(mail.outbox) == 1
    assert "interesse/bestaetigen" in mail.outbox[0].body

    path = confirmation_path(mail.outbox[0].body)
    response = client.get(path)
    assert response.status_code == 200
    assert mask_email(entry.email) in response.content.decode()
    entry.refresh_from_db()
    assert entry.status == WaitlistEntry.STATUS_PENDING
    assert len(mail.outbox) == 1

    response = client.post(path)
    assert response.status_code == 302
    assert response.url == reverse("waitlist:confirmed")
    entry.refresh_from_db()
    assert entry.status == WaitlistEntry.STATUS_CONFIRMED
    assert entry.confirmed_at is not None
    assert entry.confirmation_token_hash == ""
    assert len(mail.outbox) == 2
    assert mail.outbox[-1].to == ["info@club-zweisam.de"]
    assert "Interessent" in mail.outbox[-1].body


@override_settings(REGISTRATION_ENABLED=False, WAITLIST_RATE_LIMIT_SECONDS=0)
def test_waitlist_requires_consent(client):
    response = client.post(reverse("waitlist:index"), payload(consent=""))
    assert response.status_code == 200
    assert WaitlistEntry.objects.count() == 0
    assert (
        "Dieses Feld ist erforderlich" in response.content.decode()
        or "required" in response.content.decode()
    )


@override_settings(REGISTRATION_ENABLED=False, WAITLIST_RATE_LIMIT_SECONDS=0)
def test_waitlist_duplicate_pending_resends_confirmation(client):
    mail.outbox.clear()
    client.post(reverse("waitlist:index"), payload(), REMOTE_ADDR="10.1.2.4")
    old_hash = WaitlistEntry.objects.get().confirmation_token_hash
    response = client.post(reverse("waitlist:index"), payload(name="Neu"), REMOTE_ADDR="10.1.2.5")
    assert response.status_code == 302
    entry = WaitlistEntry.objects.get()
    assert entry.name == "Neu"
    assert entry.confirmation_token_hash != old_hash
    assert len(mail.outbox) == 2


@override_settings(REGISTRATION_ENABLED=False, WAITLIST_RATE_LIMIT_SECONDS=0)
def test_waitlist_confirmation_link_is_single_use(client):
    mail.outbox.clear()
    client.post(reverse("waitlist:index"), payload(), REMOTE_ADDR="10.1.2.6")
    path = confirmation_path(mail.outbox[0].body)
    assert client.post(path).status_code == 302
    assert client.get(path).status_code == 404


def test_waitlist_purge_only_removes_old_pending_entries():
    now = timezone.now()
    pending = WaitlistEntry.objects.create(
        email="old@example.org",
        name="Alt",
        consent_at=now,
        consent_version=CONSENT_VERSION,
        consent_text=CONSENT_TEXT,
        status=WaitlistEntry.STATUS_PENDING,
    )
    WaitlistEntry.objects.filter(pk=pending.pk).update(created_at=now - timedelta(days=31))
    confirmed = WaitlistEntry.objects.create(
        email="confirmed@example.org",
        name="Bestätigt",
        consent_at=now,
        consent_version=CONSENT_VERSION,
        consent_text=CONSENT_TEXT,
        status=WaitlistEntry.STATUS_CONFIRMED,
        confirmed_at=now,
    )
    call_command("waitlist_purge")
    assert WaitlistEntry.objects.filter(pk=pending.pk).exists() is False
    assert WaitlistEntry.objects.filter(pk=confirmed.pk).exists() is True


@override_settings(REGISTRATION_ENABLED=False)
def test_landing_shows_prelaunch_popup_and_countdown(client):
    client.get("/")
    response = client.get("/")
    body = response.content.decode()
    assert response.status_code == 200
    assert "launch-notice-title" in body
    assert "Noch nicht für die Öffentlichkeit" in body
    assert "Auf die Warteliste" in body
    assert "Interesse vormerken" in body


@override_settings(REGISTRATION_ENABLED=True)
def test_landing_hides_prelaunch_popup_when_open(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "launch-notice-title" not in response.content.decode()


@override_settings(
    REGISTRATION_ENABLED=False,
    PLATFORM_LAUNCH_AT=timezone.now() + timedelta(days=2),
)
def test_launch_countdown_renders_on_waitlist(client):
    response = client.get(reverse("waitlist:index"))
    assert response.status_code == 200
    assert "Countdown bis zum Start" in response.content.decode()
    assert response.context["launch_countdown"] is not None
    assert response.context["launch_countdown"]["days"] >= 1


@override_settings(REGISTRATION_ENABLED=False, WAITLIST_RATE_LIMIT_SECONDS=0)
def test_waitlist_admin_export_and_launch_button(client):
    now = timezone.now()
    entry = WaitlistEntry.objects.create(
        email="launch@example.org",
        name="Launch",
        message="Bitte informieren",
        consent_at=now,
        consent_version=CONSENT_VERSION,
        consent_text=CONSENT_TEXT,
        status=WaitlistEntry.STATUS_CONFIRMED,
        confirmed_at=now,
        confirmation_token_hash=hash_token("secret"),
        platform_notified_at=now,
    )
    staff = User.objects.create_superuser(
        username="waitlist-admin",
        email="admin@example.org",
        password="sehr-geheim-1234",
    )
    client.force_login(staff)

    response = client.get(reverse("admin_panel:waitlist"))
    assert response.status_code == 200
    assert "launch@example.org" in response.content.decode()

    response = client.get(reverse("admin_panel:waitlist_export"))
    assert response.status_code == 200
    assert response["Content-Type"].startswith("text/csv")
    body = response.content.decode("utf-8")
    assert "E-Mail;Name;Nachricht" in body
    assert "launch@example.org" in body
    assert "secret" not in body

    mail.outbox.clear()
    response = client.post(
        reverse("admin_panel:waitlist"),
        {"action": "send_launch", "confirm": "1"},
    )
    assert response.status_code == 302
    entry.refresh_from_db()
    assert entry.launch_notified_at is not None
    assert len(mail.outbox) == 1
    assert "freigeschaltet" in mail.outbox[0].subject


@override_settings(REGISTRATION_ENABLED=False, WAITLIST_RATE_LIMIT_SECONDS=60)
def test_waitlist_rate_limit_does_not_send_twice(client):
    cache.clear()
    mail.outbox.clear()
    client.post(
        reverse("waitlist:index"),
        payload(email="limit@example.org"),
        REMOTE_ADDR="10.1.2.7",
    )
    client.post(
        reverse("waitlist:index"),
        payload(email="limit-2@example.org"),
        REMOTE_ADDR="10.1.2.7",
    )
    assert WaitlistEntry.objects.filter(email="limit-2@example.org").exists() is False
    assert len(mail.outbox) == 1
