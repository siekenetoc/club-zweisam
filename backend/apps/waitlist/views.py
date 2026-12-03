from django.conf import settings
from django.contrib import messages
from django.core.cache import cache
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods

from apps.waitlist.forms import WaitlistForm
from apps.waitlist.models import WaitlistEntry
from apps.waitlist.services import (
    client_ip,
    confirm_entry,
    hash_token,
    load_unsubscribe_entry,
    mask_email,
    register_interest,
    unsubscribe_entry,
)


def _throttled(request) -> bool:
    seconds = getattr(settings, "WAITLIST_RATE_LIMIT_SECONDS", 60)
    if seconds <= 0:
        return False
    ip = client_ip(request)
    key = f"waitlist-rate:{ip}"
    if cache.get(key):
        return True
    cache.set(key, True, seconds)
    return False


@require_http_methods(["GET", "POST"])
def index(request):
    if request.method == "POST" and settings.REGISTRATION_ENABLED:
        return redirect("accounts:register")
    instance = None
    if request.method == "POST":
        submitted_email = (request.POST.get("email") or "").strip().lower()
        instance = WaitlistEntry.objects.filter(email=submitted_email).first()
    form = WaitlistForm(request.POST or None, instance=instance)
    if request.method == "POST" and not request.user.is_authenticated:
        if _throttled(request):
            messages.info(request, "Bitte versuche es in einer Minute noch einmal.")
            return redirect("waitlist:sent")
        if form.is_valid():
            register_interest(
                email=form.cleaned_data["email"],
                name=form.cleaned_data["name"],
                message=form.cleaned_data.get("message", ""),
                request=request,
            )
            messages.success(request, "Bitte prüfe dein Postfach und bestätige die Anmeldung.")
            return redirect("waitlist:sent")
    return render(request, "waitlist/index.html", {"form": form})


def sent(request):
    return render(request, "waitlist/sent.html")


def _entry_for_token(token):
    return WaitlistEntry.objects.filter(confirmation_token_hash=hash_token(token)).first()


@require_http_methods(["GET", "POST"])
def confirm(request, token):
    entry = _entry_for_token(token)
    if entry is None or entry.status != WaitlistEntry.STATUS_PENDING:
        return render(request, "waitlist/invalid.html", status=404)
    if entry.confirmation_expires_at is None or entry.confirmation_expires_at <= timezone.now():
        return render(request, "waitlist/invalid.html", {"expired": True}, status=410)
    masked_email = mask_email(entry.email)
    if request.method == "POST":
        result = confirm_entry(entry, token)
        if result == "expired":
            return render(request, "waitlist/invalid.html", {"expired": True}, status=410)
        if result != "confirmed":
            return render(request, "waitlist/invalid.html", status=404)
        messages.success(request, "Deine E-Mail-Adresse wurde bestätigt.")
        return redirect("waitlist:confirmed")
    return render(request, "waitlist/confirm.html", {"email": masked_email})


def confirmed(request):
    return render(request, "waitlist/confirmed.html")


@require_http_methods(["GET", "POST"])
def unsubscribe(request, token):
    entry = load_unsubscribe_entry(token)
    if entry is None:
        return render(request, "waitlist/invalid.html", status=404)
    if request.method == "POST":
        unsubscribe_entry(entry)
        return redirect("waitlist:unsubscribed")
    return render(request, "waitlist/unsubscribe.html", {"email": mask_email(entry.email)})


def unsubscribed(request):
    return render(request, "waitlist/unsubscribed.html")
