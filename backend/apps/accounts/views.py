from django.contrib import messages
from django.contrib.auth import logout
from django.contrib.auth.decorators import login_required
from django.core.serializers.json import DjangoJSONEncoder
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render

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
    EVENT_CHOICES,
    EVENT_MESSAGE_CREATED,
    NotificationPreference,
    NotificationSubscription,
    PersonalNotificationChannel,
)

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
def profile(request):
    membership = (
        Membership.objects.filter(user=request.user, revoked_at__isnull=True)
        .select_related("clubroom")
        .first()
    )
    channels = PersonalNotificationChannel.objects.filter(user=request.user)
    stream_options = _message_stream_options(request.user, membership)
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
                    "notification_channels": [
                        ("inapp", "In-App"),
                        ("email", "E-Mail"),
                        ("telegram", "Telegram"),
                        ("whatsapp", "WhatsApp"),
                        ("signal", "Signal"),
                        ("element", "Element"),
                        ("gotify", "Gotify"),
                    ],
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
            "notification_channels": [
                ("inapp", "In-App"),
                ("email", "E-Mail"),
                ("telegram", "Telegram"),
                ("whatsapp", "WhatsApp"),
                ("signal", "Signal"),
                ("element", "Element"),
                ("gotify", "Gotify"),
            ],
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
