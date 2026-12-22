import json

from allauth.account.views import SignupView
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import logout
from django.contrib.auth.decorators import login_required
from django.core.serializers.json import DjangoJSONEncoder
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.accounts.avatars import process_avatar, remove_avatar_files
from apps.accounts.gdpr import delete_user_data, export_user_data
from apps.accounts.notification_forms import (
    PersonalChannelForm,
    ProfileEditForm,
    initial_from_personal_channel,
)
from apps.clubroom.models import Membership
from apps.feed.delivery import send_via_channel
from apps.feed.models import (
    DELIVERY_PERSONAL,
    EVENT_CHOICES,
    EVENT_MESSAGE_CREATED,
    NotificationChannel,
    NotificationPreference,
    NotificationSubscription,
    PersonalNotificationChannel,
)
from apps.feed.notices import link_for_event
from apps.lounge.services import queued_count, recent_notifications


class GatedSignupView(SignupView):
    def dispatch(self, request, *args, **kwargs):
        if not settings.REGISTRATION_ENABLED:
            messages.info(
                request,
                "Die Registrierung ist noch geschlossen. Trag dich gern in die Warteliste ein.",
            )
            return redirect("waitlist:index")
        return super().dispatch(request, *args, **kwargs)


MESSAGE_STREAM_CHANNELS = (
    ("email", "E-Mail"),
    ("telegram", "Telegram"),
    ("whatsapp", "WhatsApp"),
    ("signal", "Signal"),
    ("element", "Element"),
    ("gotify", "Gotify"),
)


def _message_stream_options(user, membership):
    configured = set()
    if user.email:
        configured.add("email")
    configured.update(
        PersonalNotificationChannel.objects.filter(user=user, is_enabled=True).values_list(
            "provider", flat=True
        )
    )
    if membership is not None:
        configured.update(
            NotificationSubscription.objects.filter(
                user=user,
                is_enabled=True,
                channel__is_enabled=True,
                channel__clubroom_id=membership.clubroom_id,
                channel__delivery_mode=DELIVERY_PERSONAL,
            ).values_list("channel__provider", flat=True)
        )
    preferences = {}
    if membership is not None:
        preferences = dict(
            NotificationPreference.objects.filter(
                user=user,
                clubroom=membership.clubroom,
                event_type=EVENT_MESSAGE_CREATED,
            ).values_list("channel", "enabled")
        )
    options = []
    for key, label in MESSAGE_STREAM_CHANNELS:
        if key not in configured:
            continue
        default_enabled = key != "email"
        options.append(
            {
                "key": key,
                "label": label,
                "enabled": preferences.get(key, default_enabled),
            }
        )
    return options


@login_required
@require_POST
def avatar_parameters(request):
    try:
        payload = json.loads(request.body or "{}")
        focal_x = int(payload.get("x"))
        focal_y = int(payload.get("y"))
        zoom = int(payload.get("zoom"))
    except (TypeError, ValueError, json.JSONDecodeError):
        return JsonResponse({"ok": False, "error": "Ungültige Parameter."}, status=400)
    if not (0 <= focal_x <= 100 and 0 <= focal_y <= 100 and 100 <= zoom <= 200):
        return JsonResponse({"ok": False, "error": "Parameter außerhalb des Bereichs."}, status=400)
    user_model = request.user.__class__
    user_model.objects.filter(pk=request.user.pk).update(
        avatar_focal_x=focal_x, avatar_focal_y=focal_y, avatar_zoom=zoom
    )
    return JsonResponse({"ok": True, "x": focal_x, "y": focal_y, "zoom": zoom})


def _notification_matrix(user, membership, stream_options):
    columns = [{"key": "inapp", "label": "Im Portal"}]
    columns.extend(
        {"key": option["key"], "label": option["label"]}
        for option in stream_options
        if option["key"] != "inapp"
    )
    preferences = {}
    if membership is not None:
        preferences = {
            (preference.event_type, preference.channel): preference.enabled
            for preference in NotificationPreference.objects.filter(
                user=user, clubroom=membership.clubroom
            )
        }
    rows = []
    for event_type, label in EVENT_CHOICES:
        cells = []
        for column in columns:
            default_enabled = column["key"] != "email"
            cells.append(
                {
                    "key": column["key"],
                    "label": column["label"],
                    "enabled": preferences.get((event_type, column["key"]), default_enabled),
                }
            )
        rows.append({"key": event_type, "label": label, "cells": cells})
    return columns, rows


def _portal_notification_context(user, membership):
    if membership is None:
        return {
            "portal_channels": [],
            "safe_mode_active": user.is_safe_mode_active,
            "queued_count": 0,
            "recent_notifications": [],
        }
    channels = list(
        NotificationChannel.objects.filter(
            clubroom=membership.clubroom,
            is_enabled=True,
            delivery_mode=DELIVERY_PERSONAL,
        )
    )
    subscriptions = {
        subscription.channel_id: subscription
        for subscription in NotificationSubscription.objects.filter(user=user, channel__in=channels)
    }
    portal_channels = [
        {
            "channel": channel,
            "subscription": subscriptions.get(channel.pk),
            "destination": (
                subscriptions[channel.pk].destination if channel.pk in subscriptions else ""
            ),
        }
        for channel in channels
    ]
    recent = list(recent_notifications(user))
    for notification in recent:
        if not notification.link_path:
            notification.link_path = link_for_event(notification.event_type)
    return {
        "portal_channels": portal_channels,
        "safe_mode_active": user.is_safe_mode_active,
        "queued_count": queued_count(user),
        "recent_notifications": recent,
    }


@login_required
def profile(request):
    membership = (
        Membership.objects.filter(user=request.user, revoked_at__isnull=True)
        .select_related("clubroom")
        .first()
    )
    channels = PersonalNotificationChannel.objects.filter(user=request.user)
    stream_options = _message_stream_options(request.user, membership)
    matrix_columns, notification_matrix = _notification_matrix(
        request.user, membership, stream_options
    )
    profile_form = ProfileEditForm(instance=request.user)
    channel = None
    channel_id = request.POST.get("channel_id") or request.GET.get("channel")
    if channel_id:
        channel = get_object_or_404(PersonalNotificationChannel, pk=channel_id, user=request.user)

    if request.method == "POST":
        action = request.POST.get("action")
        if request.user.is_staff and action in {"delete", "test", "save"}:
            messages.error(
                request,
                "Admin-Konten können keine persönlichen Push-Kanäle anlegen. "
                "Bitte einen separaten Nicht-Staff-Account verwenden.",
            )
            return redirect("accounts:profile")
        if action == "profile_save":
            profile_form = ProfileEditForm(request.POST, request.FILES, instance=request.user)
            if profile_form.is_valid():
                old_avatar_files = [request.user.avatar.name, request.user.avatar_thumb.name]
                user = profile_form.save(commit=False)
                if profile_form.cleaned_data.get("remove_avatar"):
                    remove_avatar_files(user, names=old_avatar_files)
                    user.avatar = ""
                    user.avatar_thumb = ""
                uploaded_avatar = profile_form.cleaned_data.get("avatar")
                if uploaded_avatar and hasattr(uploaded_avatar, "read"):
                    process_avatar(user, uploaded_avatar, old_files=old_avatar_files)
                user.save()
                if membership is not None and membership.role == "owner":
                    from apps.profiles.services import maybe_complete_onboarding

                    maybe_complete_onboarding(clubroom=membership.clubroom, user=request.user)
                messages.success(request, "Profildaten gespeichert.")
                return redirect("accounts:profile")
            return render(
                request,
                "accounts/profile.html",
                {
                    "membership": membership,
                    "channels": channels,
                    "form": PersonalChannelForm(user=request.user),
                    "profile_form": profile_form,
                    "editing": None,
                    "event_types": EVENT_CHOICES,
                    "notification_preferences": NotificationPreference.objects.filter(
                        user=request.user
                    ),
                    "stream_options": stream_options,
                    "matrix_columns": matrix_columns,
                    "notification_matrix": notification_matrix,
                    "notification_channels": [
                        ("inapp", "In-App"),
                        ("email", "E-Mail"),
                        ("telegram", "Telegram"),
                        ("whatsapp", "WhatsApp"),
                        ("signal", "Signal"),
                        ("element", "Element"),
                        ("gotify", "Gotify"),
                    ],
                    **_portal_notification_context(request.user, membership),
                },
            )
        if action == "message_stream_save":
            if membership is None:
                messages.error(request, "Kein Clubraum für Benachrichtigungen.")
            else:
                options = _message_stream_options(request.user, membership)
                allowed = {option["key"] for option in options}
                selected = set(request.POST.getlist("stream_channel")) & allowed
                for option in options:
                    NotificationPreference.objects.update_or_create(
                        user=request.user,
                        clubroom=membership.clubroom,
                        event_type=EVENT_MESSAGE_CREATED,
                        channel=option["key"],
                        defaults={"enabled": option["key"] in selected},
                    )
                messages.success(request, "Nachrichtenstream-Einstellungen gespeichert.")
            return redirect("accounts:profile")
        if action == "shared_email_fallback_save":
            request.user.shared_email_fallback = request.POST.get("shared_email_fallback") == "on"
            request.user.save(update_fields=["shared_email_fallback"])
            messages.success(request, "E-Mail-Fallback gespeichert.")
            return redirect("accounts:profile")
        if action == "notification_matrix_save":
            valid_events = {value for value, _ in EVENT_CHOICES}
            valid_channels = {column["key"] for column in matrix_columns}
            if membership is None:
                messages.error(request, "Kein Clubraum für Benachrichtigungen.")
            else:
                for event_type in valid_events:
                    for channel in valid_channels:
                        enabled = request.POST.get(f"notif_{event_type}_{channel}") == "on"
                        NotificationPreference.objects.update_or_create(
                            user=request.user,
                            clubroom=membership.clubroom,
                            event_type=event_type,
                            channel=channel,
                            defaults={"enabled": enabled},
                        )
                messages.success(request, "Benachrichtigungsmatrix gespeichert.")
            return redirect("accounts:profile")
        if action == "notification_pref_save":
            event_type = request.POST.get("event_type", "")
            pref_channel = request.POST.get("channel", "inapp")
            valid_events = {value for value, _ in EVENT_CHOICES}
            valid_channels = {
                "inapp",
                "email",
                "telegram",
                "whatsapp",
                "signal",
                "element",
                "gotify",
                "webpush",
            }
            if event_type not in valid_events or pref_channel not in valid_channels:
                messages.error(request, "Ungültige Benachrichtigungsauswahl.")
            elif membership is None:
                messages.error(request, "Kein Clubraum für Benachrichtigungen.")
            else:
                NotificationPreference.objects.update_or_create(
                    user=request.user,
                    clubroom=membership.clubroom,
                    event_type=event_type,
                    channel=pref_channel,
                    defaults={"enabled": request.POST.get("enabled") == "on"},
                )
                messages.success(request, "Benachrichtigungseinstellung gespeichert.")
            return redirect("accounts:profile")
        if action == "delete" and channel is not None:
            channel.delete()
            messages.success(request, "Persönlicher Push-Kanal gelöscht.")
            return redirect("accounts:profile")
        if action == "test" and channel is not None:
            config = channel.get_config()
            if send_via_channel(channel, config.get("default_target", "")):
                messages.success(request, "Testnachricht gesendet.")
            else:
                messages.error(request, "Testnachricht fehlgeschlagen. Logs prüfen.")
            return redirect("accounts:profile")

        form = PersonalChannelForm(request.POST, user=request.user)
        if form.is_valid():
            if channel is None:
                if channels.count() >= 5:
                    messages.error(request, "Maximal fünf persönliche Kanäle.")
                    return redirect("accounts:profile")
                channel = PersonalNotificationChannel(user=request.user)
            channel.provider = form.cleaned_data["provider"]
            channel.label = form.cleaned_data["label"]
            channel.is_enabled = form.cleaned_data["is_enabled"]
            channel.set_config(form.cleaned_data["config"])
            channel.save()
            if action == "save_and_test":
                if send_via_channel(channel, channel.get_config().get("default_target", "")):
                    messages.success(
                        request, "Persönlicher Push-Kanal gespeichert. Testnachricht gesendet."
                    )
                else:
                    messages.error(
                        request,
                        "Persönlicher Push-Kanal gespeichert, aber die Testnachricht ist fehlgeschlagen.",
                    )
                return redirect("accounts:profile")
            messages.success(request, "Persönlicher Push-Kanal gespeichert.")
            return redirect("accounts:profile")
    else:
        form = PersonalChannelForm(
            initial=initial_from_personal_channel(channel) if channel else None,
            user=request.user,
        )

    return render(
        request,
        "accounts/profile.html",
        {
            "membership": membership,
            "channels": channels,
            "form": form,
            "profile_form": profile_form,
            "editing": channel,
            "event_types": EVENT_CHOICES,
            "notification_preferences": NotificationPreference.objects.filter(user=request.user),
            "stream_options": stream_options,
            "matrix_columns": matrix_columns,
            "notification_matrix": notification_matrix,
            "notification_channels": [
                ("inapp", "In-App"),
                ("email", "E-Mail"),
                ("telegram", "Telegram"),
                ("whatsapp", "WhatsApp"),
                ("signal", "Signal"),
                ("element", "Element"),
                ("gotify", "Gotify"),
            ],
            **_portal_notification_context(request.user, membership),
        },
    )


@login_required
def data_export(request):
    payload = export_user_data(request.user)
    response = JsonResponse(
        payload,
        encoder=DjangoJSONEncoder,
        json_dumps_params={"ensure_ascii": False, "indent": 2},
    )
    response["Content-Disposition"] = 'attachment; filename="club-zweisam-export.json"'
    return response


@login_required
def delete_account(request):
    if request.method == "POST":
        password = request.POST.get("password", "")
        if not request.user.check_password(password):
            messages.error(request, "Passwort ist nicht korrekt.")
            return redirect("accounts:delete")
        if request.POST.get("confirm") != "1":
            messages.error(request, "Löschung muss bestätigt werden.")
            return redirect("accounts:delete")
        user = request.user
        logout(request)
        delete_user_data(user)
        messages.success(
            request,
            "Konto anonymisiert und personenbezogene Inhalte gelöscht. "
            "Audit-Einträge bleiben aus Sicherheitsgründen pseudonym erhalten.",
        )
        return redirect("clubroom:home")
    return render(request, "accounts/delete.html")
