import logging
import smtplib
from io import BytesIO
from urllib.parse import quote

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.clubroom.forms import (
    ClubroomForm,
    ClubroomSettingsForm,
    InvitationForm,
    TelegramGroupSettingsForm,
)
from apps.clubroom.models import (
    ClubroomRolePermission,
    Invitation,
    Membership,
    hash_token,
)
from apps.clubroom.permissions import (
    MODULE_LABELS,
    MODULES,
    OWNER,
    ROLE_CHOICES,
    ROLE_LABELS,
    default_permissions_for,
)
from apps.clubroom.services import (
    accept_invitation,
    active_membership_for,
    create_clubroom,
    ensure_role_permissions,
    invite_member,
    pending_invitations_for_email,
    resend_invitation,
    revoke_invitation,
    revoke_membership,
    send_invitation_email,
)
from apps.core.audit import AuditEntry
from apps.core.live import is_htmx
from apps.core.navigation import resolve_rubrics
from apps.feed.delivery import notification_text, send_via_channel
from apps.feed.models import DELIVERY_GROUP, PROVIDER_TELEGRAM, NotificationChannel
from apps.feed.routing import (
    EVENT_CATEGORY_KEYS,
    ensure_group_setup_code,
    group_target,
    rotate_group_setup_code,
)
from apps.feed.telegram import (
    TelegramError,
    discover_group_by_setup_code,
    get_bot_username,
)
from apps.pages.instagram import visible_instagram_posts
from apps.pages.seo import active_landing_faqs, landing_seo

logger = logging.getLogger(__name__)

HERO_SLIDES = (
    {
        "image": "brand/hero-chat.webp",
        "label": "Euer Alltag",
        "claim": "Alltag, Nähe und schwierige Gespräche an einem geschützten Ort.",
        "alt": "Mobiler Chat im Club Zweisam Portal",
    },
    {
        "image": "brand/hero-talk.webp",
        "label": "Consent & Grenzen",
        "claim": "Consent, Grenzen und Safeword sind keine Extras, sondern Teil des Designs.",
        "alt": "Deep-Talk-Ansicht mit Time-out und Krisenmodus",
    },
    {
        "image": "brand/hero-invite.webp",
        "label": "Mit Begleitung",
        "claim": "Auf Wunsch mit Mediator, Berater oder einem vertrauten Menschen.",
        "alt": "Einladungsansicht mit Rollen für Berater und Mediator",
    },
)


def home(request):
    if not request.user.is_authenticated:
        faq_items = active_landing_faqs()
        return render(
            request,
            "home.html",
            {
                "seo": landing_seo(request, faq_items=faq_items),
                "hero_slides": HERO_SLIDES,
                "landing_rubrics": resolve_rubrics(include_all=True),
                "landing_faq": faq_items,
                "instagram_posts": visible_instagram_posts(),
            },
        )

    membership = active_membership_for(request.user)
    if membership is not None:
        clubroom = membership.clubroom
        onboarding_needed = False
        if membership.role == OWNER:
            from apps.profiles.services import get_progress

            progress = get_progress(clubroom, request.user)
            onboarding_needed = progress is None or progress.completed_at is None
        return render(
            request,
            "clubroom/detail.html",
            {
                "clubroom": clubroom,
                "membership": membership,
                "members": clubroom.active_memberships(),
                "pending_invitations": clubroom.invitations.filter(
                    accepted_at__isnull=True,
                    revoked_at__isnull=True,
                    expires_at__gt=timezone.now(),
                ).select_related("invited_by"),
                "is_owner": membership.role == OWNER,
                "role_label": ROLE_LABELS.get(membership.role, membership.role),
                "onboarding_needed": onboarding_needed,
            },
        )

    return render(
        request,
        "clubroom/overview.html",
        {"invitations": pending_invitations_for_email(request.user.email)},
    )


@login_required
def clubroom_create(request):
    if active_membership_for(request.user) is not None:
        messages.info(request, "Du bist bereits Mitglied eines Clubraums.")
        return redirect("clubroom:home")

    if request.method == "POST":
        form = ClubroomForm(request.POST)
        if form.is_valid():
            try:
                clubroom = create_clubroom(
                    user=request.user,
                    name=form.cleaned_data["name"],
                    safe_word=form.cleaned_data["safe_word"],
                    rules=form.cleaned_data["rules"],
                )
            except ValidationError as exc:
                form.add_error(None, exc)
            else:
                messages.success(request, f"Clubraum „{clubroom.name}“ wurde gegründet.")
                return redirect("clubroom:home")
    else:
        form = ClubroomForm()

    return render(request, "clubroom/create.html", {"form": form})


def _bot_username_for_channel(channel):
    config = channel.get_config()
    username = (config.get("bot_username") or "").strip()
    if username:
        return username
    token = (config.get("bot_token") or "").strip()
    if not token:
        return ""
    try:
        username = get_bot_username(token)
    except TelegramError:
        return ""
    if username:
        config["bot_username"] = username
        channel.set_config(config)
        channel.save(update_fields=["config", "updated_at"])
    return username


def _telegram_group_channel(clubroom):
    channel = NotificationChannel.objects.filter(
        clubroom=clubroom,
        provider=PROVIDER_TELEGRAM,
        delivery_mode=DELIVERY_GROUP,
    ).first()
    if channel is None:
        channel = (
            NotificationChannel.objects.filter(
                clubroom=clubroom,
                provider=PROVIDER_TELEGRAM,
            )
            .order_by("id")
            .first()
        )
    return channel


def _group_owner_label(clubroom) -> str:
    names = [
        membership.user.display_label
        for membership in Membership.objects.filter(
            clubroom=clubroom, revoked_at__isnull=True, role=OWNER
        ).select_related("user")
    ]
    if not names:
        return "den Hauptmitgliedern"
    if len(names) == 1:
        return names[0]
    if len(names) == 2:
        return f"{names[0]} und {names[1]}"
    return f"{', '.join(names[:-1])} und {names[-1]}"


def _render_clubroom_settings(
    request,
    membership,
    *,
    form=None,
    group_form=None,
    telegram_chats=None,
):
    clubroom = membership.clubroom
    ensure_role_permissions(clubroom)
    configured = {
        (permission.role, permission.module): permission.allowed
        for permission in clubroom.role_permissions.all()
    }
    role_rows = []
    for role, label in ROLE_CHOICES:
        defaults = default_permissions_for(role)
        cells = []
        for module in MODULES:
            allowed = configured.get((role, module), defaults.get(module, False))
            if role == OWNER:
                allowed = True
            cells.append({"module": module, "label": MODULE_LABELS[module], "allowed": allowed})
        role_rows.append(
            {
                "role": role,
                "label": label,
                "is_owner": role == OWNER,
                "is_guest": role == "guest",
                "cells": cells,
            }
        )
    group_channel = _telegram_group_channel(clubroom)
    group_owner_label = _group_owner_label(clubroom)
    group_setup_code = ensure_group_setup_code(group_channel) if group_channel is not None else ""
    bot_username = _bot_username_for_channel(group_channel) if group_channel is not None else ""
    group_start_url = (
        f"https://t.me/{quote(bot_username)}?startgroup={quote(group_setup_code)}"
        if bot_username and group_setup_code
        else ""
    )
    group_target_value = group_target(group_channel) if group_channel is not None else None
    group_connected = bool(
        group_channel is not None
        and group_channel.delivery_mode == DELIVERY_GROUP
        and group_channel.is_enabled
        and group_target_value
    )
    if group_form is None:
        group_initial = None
        if group_channel is not None:
            group_initial = {
                "default_target": group_channel.get_config().get("default_target", ""),
                "is_enabled": group_channel.is_enabled,
                "event_categories": group_channel.event_categories or list(EVENT_CATEGORY_KEYS),
            }
        group_form = TelegramGroupSettingsForm(initial=group_initial)
    if form is None:
        form = ClubroomSettingsForm(instance=clubroom)
    template = "clubroom/_settings_content.html" if is_htmx(request) else "clubroom/settings.html"
    return render(
        request,
        template,
        {
            "form": form,
            "clubroom": clubroom,
            "role_rows": role_rows,
            "module_count": len(MODULES),
            "group_channel": group_channel,
            "group_form": group_form,
            "group_owner_label": group_owner_label,
            "group_setup_code": group_setup_code,
            "group_start_url": group_start_url,
            "group_target_value": group_target_value,
            "group_connected": group_connected,
            "telegram_chats": telegram_chats or [],
            "is_htmx": is_htmx(request),
        },
    )


@login_required
def clubroom_settings(request):
    membership = active_membership_for(request.user)
    if membership is None:
        raise Http404
    if membership.role != OWNER:
        raise PermissionDenied("Nur Hauptmitglieder dürfen den Clubraum bearbeiten.")
    clubroom = membership.clubroom
    action = request.POST.get("action", "") if request.method == "POST" else ""

    if action == "roles":
        ensure_role_permissions(clubroom)
        changed = 0
        for role, _ in ROLE_CHOICES:
            if role == OWNER:
                continue
            for module in MODULES:
                allowed = request.POST.get(f"perm_{role}_{module}") == "on"
                permission = ClubroomRolePermission.objects.filter(
                    clubroom=clubroom, role=role, module=module
                ).first()
                if permission is None:
                    ClubroomRolePermission.objects.create(
                        clubroom=clubroom, role=role, module=module, allowed=allowed
                    )
                    changed += 1
                elif permission.allowed != allowed:
                    permission.allowed = allowed
                    permission.save(update_fields=["allowed"])
                    changed += 1
        AuditEntry.objects.create(
            actor=request.user,
            action="clubroom.role_permissions.update",
            target_type="clubroom.clubroom",
            target_id=str(clubroom.pk),
            metadata={"changed": changed},
        )
        messages.success(request, "Rollen- und Modulzugriffe gespeichert.")
        if is_htmx(request):
            return _render_clubroom_settings(request, membership)
        return redirect("clubroom:settings")

    group_channel = _telegram_group_channel(clubroom)
    if action.startswith("telegram_group_"):
        if group_channel is None:
            messages.error(
                request, "Der Plattform-Admin muss zuerst den Telegram-Bot-Kanal anlegen."
            )
            if is_htmx(request):
                return _render_clubroom_settings(request, membership)
            return redirect("clubroom:settings")
        if action == "telegram_group_save":
            group_form = TelegramGroupSettingsForm(request.POST)
            if group_form.is_valid():
                effective_previous = group_target(group_channel) is not None
                config = group_channel.get_config()
                config["default_target"] = group_form.cleaned_data["default_target"]
                group_channel.set_config(config)
                group_channel.delivery_mode = DELIVERY_GROUP
                group_channel.is_enabled = group_form.cleaned_data["is_enabled"]
                group_channel.event_categories = list(group_form.cleaned_data["event_categories"])
                group_channel.save()
                if not group_target(group_channel):
                    messages.warning(
                        request,
                        "Die Gruppe ist ohne gültige Gruppen-ID noch nicht aktiv verbunden.",
                    )
                elif not effective_previous:
                    rotate_group_setup_code(group_channel)
                AuditEntry.objects.create(
                    actor=request.user,
                    action="clubroom.telegram_group.update",
                    target_type="clubroom.clubroom",
                    target_id=str(clubroom.pk),
                    metadata={"channel_id": group_channel.pk, "enabled": group_channel.is_enabled},
                )
                messages.success(request, "Telegram-Gruppe gespeichert.")
                if is_htmx(request):
                    return _render_clubroom_settings(request, membership)
                return redirect("clubroom:settings")
            return _render_clubroom_settings(request, membership, group_form=group_form)
        if action == "telegram_group_use":
            target = (request.POST.get("target") or "").strip()
            try:
                valid = int(target) < 0
            except (TypeError, ValueError):
                valid = False
            if valid:
                config = group_channel.get_config()
                config["default_target"] = target
                group_channel.set_config(config)
                group_channel.delivery_mode = DELIVERY_GROUP
                group_channel.is_enabled = True
                group_channel.save(
                    update_fields=[
                        "config",
                        "delivery_mode",
                        "is_enabled",
                        "updated_at",
                    ]
                )
                rotate_group_setup_code(group_channel)
                messages.success(
                    request, "Gruppe verbunden und aktiviert. Der Setup-Code wurde erneuert."
                )
            else:
                messages.error(request, "Ungültige Gruppen-Chat-ID.")
            if is_htmx(request):
                return _render_clubroom_settings(request, membership)
            return redirect("clubroom:settings")
        if action == "telegram_group_discover":
            token = (group_channel.get_config().get("bot_token") or "").strip()
            setup_code = ensure_group_setup_code(group_channel)
            telegram_chats = []
            discover_error = False
            try:
                telegram_chats = discover_group_by_setup_code(token, setup_code)
            except TelegramError as exc:
                discover_error = True
                messages.error(request, f"Chat-ID-Ermittlung fehlgeschlagen: {exc}")
            if not telegram_chats and not discover_error:
                messages.warning(
                    request,
                    f"Keine passende Gruppe gefunden. Bot in die Gruppe einladen und dort "
                    f"/start {setup_code} senden; danach erneut „Chat-ID ermitteln“.",
                )
            return _render_clubroom_settings(request, membership, telegram_chats=telegram_chats)
        if action == "telegram_group_test":
            target = group_target(group_channel)
            if target is None:
                messages.error(request, "Bitte zuerst eine gültige Gruppen-Chat-ID speichern.")
            elif send_via_channel(group_channel, target, notification_text()):
                messages.success(request, "Testnachricht in die Gruppe gesendet.")
            else:
                messages.error(request, "Testnachricht fehlgeschlagen. Logs prüfen.")
            if is_htmx(request):
                return _render_clubroom_settings(request, membership)
            return redirect("clubroom:settings")

    if request.method == "POST":
        form = ClubroomSettingsForm(request.POST, instance=clubroom)
        if form.is_valid():
            form.save()
            messages.success(request, "Clubraum-Einstellungen gespeichert.")
            if is_htmx(request):
                return _render_clubroom_settings(request, membership, form=form)
            return redirect("clubroom:home")
    else:
        form = ClubroomSettingsForm(instance=clubroom)
    return _render_clubroom_settings(request, membership, form=form)


@login_required
def telegram_group_qr(request):
    membership = active_membership_for(request.user)
    if membership is None:
        raise Http404
    if membership.role != OWNER:
        raise PermissionDenied("Nur Hauptmitglieder dürfen die Gruppe konfigurieren.")
    channel = _telegram_group_channel(membership.clubroom)
    if channel is None:
        raise Http404
    code = ensure_group_setup_code(channel)
    username = _bot_username_for_channel(channel)
    if not username:
        raise Http404
    start_url = f"https://t.me/{quote(username)}?startgroup={quote(code)}"
    import qrcode
    from qrcode.image.svg import SvgPathImage

    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=10,
        border=3,
    )
    qr.add_data(start_url)
    qr.make(fit=True)
    image = qr.make_image(image_factory=SvgPathImage)
    buffer = BytesIO()
    image.save(buffer)
    return HttpResponse(buffer.getvalue(), content_type="image/svg+xml")


@login_required
def invitation_create(request):
    membership = active_membership_for(request.user)
    if membership is None:
        raise Http404
    if membership.role != OWNER:
        raise PermissionDenied("Nur Hauptmitglieder dürfen einladen.")

    if request.method == "POST":
        form = InvitationForm(request.POST)
        if form.is_valid():
            try:
                invitation, raw_token = invite_member(
                    clubroom=membership.clubroom,
                    email=form.cleaned_data["email"],
                    role=form.cleaned_data["role"],
                    invited_by=request.user,
                )
            except ValidationError as exc:
                form.add_error(None, exc)
            else:
                accept_url = (
                    f"{settings.PORTAL_BASE_URL.rstrip('/')}"
                    f"{reverse('clubroom:invitation_accept', kwargs={'token': raw_token})}"
                )
                try:
                    send_invitation_email(invitation=invitation, accept_url=accept_url)
                except (OSError, smtplib.SMTPException):
                    logger.exception("Einladungs-E-Mail konnte nicht versendet werden.")
                    invitation.revoke()
                    form.add_error(
                        None,
                        "Die Einladung konnte nicht per E-Mail versendet werden. "
                        "Bitte später erneut versuchen.",
                    )
                else:
                    messages.success(
                        request,
                        f"Einladung an {invitation.email} wurde versendet.",
                    )
                    return redirect("clubroom:home")
    else:
        form = InvitationForm()

    return render(
        request,
        "clubroom/invite.html",
        {
            "form": form,
            "clubroom": membership.clubroom,
            "pending_invitations": membership.clubroom.invitations.filter(
                accepted_at__isnull=True,
                revoked_at__isnull=True,
                expires_at__gt=timezone.now(),
            ).select_related("invited_by"),
        },
    )


def invitation_accept(request, token):
    token_hash = hash_token(token)
    invitation = (
        Invitation.objects.select_related("clubroom", "invited_by")
        .filter(token_hash=token_hash)
        .first()
    )
    if invitation is None:
        raise Http404

    if request.method == "POST":
        if not request.user.is_authenticated:
            return redirect(f"{reverse('accounts:login')}?next={quote(request.path)}")
        try:
            membership = accept_invitation(raw_token=token, user=request.user)
        except ValidationError as exc:
            for message in exc.messages:
                messages.error(request, message)
            return redirect("clubroom:home")
        messages.success(
            request,
            f"Willkommen im Clubraum „{membership.clubroom.name}“ "
            f"als {ROLE_LABELS.get(membership.role, membership.role)}.",
        )
        return redirect("clubroom:home")

    return render(
        request,
        "clubroom/accept.html",
        {
            "invitation": invitation,
            "role_label": ROLE_LABELS.get(invitation.role, invitation.role),
            "email_matches": (
                request.user.is_authenticated
                and invitation.email.lower() == (request.user.email or "").lower()
            ),
        },
    )


@login_required
@require_POST
def invitation_resend(request, pk):
    invitation = get_object_or_404(Invitation, pk=pk)
    if active_membership_for(request.user) is None:
        raise Http404
    try:
        invitation, raw_token = resend_invitation(invitation=invitation, actor=request.user)
        accept_url = (
            f"{settings.PORTAL_BASE_URL.rstrip('/')}"
            f"{reverse('clubroom:invitation_accept', kwargs={'token': raw_token})}"
        )
        send_invitation_email(invitation=invitation, accept_url=accept_url)
    except (ValidationError, OSError, smtplib.SMTPException) as exc:
        if isinstance(exc, ValidationError):
            for message in exc.messages:
                messages.error(request, message)
        else:
            logger.exception("Einladungs-E-Mail konnte nicht erneut versendet werden.")
            messages.error(request, "Einladung konnte nicht versendet werden.")
    else:
        messages.success(request, "Einladung wurde erneut gesendet.")
    return redirect("clubroom:home")


@login_required
@require_POST
def invitation_revoke(request, pk):
    invitation = get_object_or_404(Invitation, pk=pk)
    if active_membership_for(request.user) is None:
        raise Http404
    try:
        revoke_invitation(invitation=invitation, actor=request.user)
    except ValidationError as exc:
        for message in exc.messages:
            messages.error(request, message)
    else:
        messages.success(request, "Einladung wurde widerrufen.")
    return redirect("clubroom:home")


@login_required
@require_POST
def membership_revoke(request, pk):
    target = get_object_or_404(Membership, pk=pk)
    if active_membership_for(request.user) is None:
        raise Http404
    try:
        revoke_membership(membership=target, actor=request.user)
    except ValidationError as exc:
        for message in exc.messages:
            messages.error(request, message)
    else:
        messages.success(request, f"{target.user.username} wurde entfernt.")
    return redirect("clubroom:home")
