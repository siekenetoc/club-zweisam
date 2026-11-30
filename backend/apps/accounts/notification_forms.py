from django import forms
from django.core.exceptions import ValidationError

from apps.clubroom.forms import StyledFormMixin
from apps.feed.models import PersonalNotificationChannel


class PersonalChannelForm(StyledFormMixin, forms.Form):
    channel_id = forms.IntegerField(required=False, widget=forms.HiddenInput)
    provider = forms.ChoiceField(
        label="Messenger",
        choices=(
            ("telegram", "Telegram Bot"),
            ("whatsapp", "WhatsApp Cloud API"),
        ),
    )
    label = forms.CharField(label="Bezeichnung", max_length=80)
    default_target = forms.CharField(label="Ziel (Telefonnummer oder Chat-ID)", max_length=255)
    is_enabled = forms.BooleanField(label="Kanal aktiv", required=False)

    telegram_bot_token = forms.CharField(
        label="Telegram Bot-Token",
        required=False,
        widget=forms.PasswordInput(render_value=True),
    )
    whatsapp_access_token = forms.CharField(
        label="WhatsApp Access Token",
        required=False,
        widget=forms.PasswordInput(render_value=True),
    )
    whatsapp_phone_number_id = forms.CharField(label="WhatsApp Phone Number ID", required=False)
    whatsapp_template_name = forms.CharField(
        label="WhatsApp Template-Name (optional)", required=False
    )
    whatsapp_template_language = forms.CharField(
        label="Template-Sprache", required=False, initial="de"
    )
    whatsapp_api_version = forms.CharField(
        label="Graph-API-Version", required=False, initial="v23.0"
    )

    def __init__(self, *args, user=None, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)
        self._style_fields()

    def clean_label(self):
        label = self.cleaned_data["label"].strip()
        existing = PersonalNotificationChannel.objects.filter(user=self.user, label=label)
        if self.cleaned_data.get("channel_id"):
            existing = existing.exclude(pk=self.cleaned_data["channel_id"])
        if existing.exists():
            raise ValidationError("Diese Bezeichnung ist bereits vergeben.")
        return label

    def clean(self):
        cleaned = super().clean()
        provider = cleaned.get("provider")
        if not cleaned.get("default_target", "").strip():
            self.add_error("default_target", "Ein Ziel ist erforderlich.")
        if provider == "telegram":
            if not cleaned.get("telegram_bot_token"):
                self.add_error("telegram_bot_token", "Bot-Token ist erforderlich.")
            cleaned["config"] = {
                "bot_token": cleaned.get("telegram_bot_token", ""),
                "default_target": cleaned.get("default_target", "").strip(),
            }
        elif provider == "whatsapp":
            for field in ("whatsapp_access_token", "whatsapp_phone_number_id"):
                if not cleaned.get(field):
                    self.add_error(field, "Pflichtfeld für WhatsApp.")
            cleaned["config"] = {
                "access_token": cleaned.get("whatsapp_access_token", ""),
                "phone_number_id": cleaned.get("whatsapp_phone_number_id", ""),
                "template_name": cleaned.get("whatsapp_template_name", ""),
                "template_language": cleaned.get("whatsapp_template_language") or "de",
                "api_version": cleaned.get("whatsapp_api_version") or "v23.0",
                "default_target": cleaned.get("default_target", "").strip(),
            }
        return cleaned


def initial_from_personal_channel(channel):
    config = channel.get_config()
    initial = {
        "channel_id": channel.pk,
        "provider": channel.provider,
        "label": channel.label,
        "default_target": config.get("default_target", ""),
        "is_enabled": channel.is_enabled,
    }
    if channel.provider == "telegram":
        initial["telegram_bot_token"] = config.get("bot_token", "")
    elif channel.provider == "whatsapp":
        initial.update(
            {
                "whatsapp_access_token": config.get("access_token", ""),
                "whatsapp_phone_number_id": config.get("phone_number_id", ""),
                "whatsapp_template_name": config.get("template_name", ""),
                "whatsapp_template_language": config.get("template_language", "de"),
                "whatsapp_api_version": config.get("api_version", "v23.0"),
            }
        )
    return initial


class ProfileEditForm(StyledFormMixin, forms.ModelForm):
    remove_avatar = forms.BooleanField(label="Profilbild entfernen", required=False)
    avatar_focal_x = forms.IntegerField(
        label="Bildausschnitt links/rechts",
        required=False,
        min_value=0,
        max_value=100,
    )
    avatar_focal_y = forms.IntegerField(
        label="Bildausschnitt oben/unten",
        required=False,
        min_value=0,
        max_value=100,
    )
    avatar_zoom = forms.IntegerField(
        label="Zoom",
        required=False,
        min_value=100,
        max_value=200,
    )

    class Meta:
        from apps.accounts.models import User

        model = User
        fields = (
            "username",
            "display_name",
            "first_name",
            "last_name",
            "pronouns",
            "timezone",
            "bio",
            "avatar",
            "avatar_focal_x",
            "avatar_focal_y",
            "avatar_zoom",
        )
        labels = {
            "username": "Benutzername",
            "display_name": "Anzeigename",
            "first_name": "Vorname",
            "last_name": "Nachname",
            "pronouns": "Pronomen",
            "timezone": "Zeitzone",
            "bio": "Über mich",
            "avatar": "Profilbild",
            "avatar_focal_x": "Bildausschnitt links/rechts",
            "avatar_focal_y": "Bildausschnitt oben/unten",
            "avatar_zoom": "Zoom",
        }
        widgets = {
            "bio": forms.Textarea(attrs={"rows": 4}),
            "avatar": forms.FileInput(attrs={"accept": "image/jpeg,image/png,image/webp"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._style_fields()

    def clean_avatar(self):
        avatar = self.cleaned_data.get("avatar")
        if avatar and getattr(avatar, "size", 0) > 5 * 1024 * 1024:
            raise ValidationError("Das Profilbild darf höchstens 5 MB groß sein.")
        if avatar and hasattr(avatar, "content_type"):
            if avatar.content_type not in {"image/jpeg", "image/png", "image/webp"}:
                raise ValidationError("Erlaubt sind JPEG, PNG und WebP.")
        return avatar

    def clean_avatar_focal_x(self):
        return self.cleaned_data.get("avatar_focal_x") or 50

    def clean_avatar_focal_y(self):
        return self.cleaned_data.get("avatar_focal_y") or 50

    def clean_avatar_zoom(self):
        return self.cleaned_data.get("avatar_zoom") or 100
