from django.conf import settings
from django.db import models

from apps.clubroom.models import Clubroom
from apps.core.crypto import EncryptedTextField
from apps.core.models import SoftDeleteModel, TimestampedModel

EVENT_CLUBROOM_CREATED = "clubroom.created"
EVENT_MEMBER_JOINED = "member.joined"
EVENT_MEMBER_REMOVED = "member.removed"
EVENT_WISH_CREATED = "wish.created"
EVENT_WISH_SHARED = "wish.shared"
EVENT_WISH_DECIDED = "wish.decided"
EVENT_WISH_RESPONDED = "wish.responded"
EVENT_WISH_FULFILLED = "wish.fulfilled"
EVENT_WISH_CONFIRMED = "wish.confirmed"
EVENT_MATCH_RELEASED = "match.released"
EVENT_ROUND_STARTED = "roulette.round.started"
EVENT_BLIND_ROUND_STARTED = "roulette.blind.started"
EVENT_BLIND_ANSWER = "roulette.blind.answer"
EVENT_BLIND_BOUNDARY = "roulette.blind.boundary"
EVENT_BLIND_GUESS = "roulette.blind.guess"
EVENT_BLIND_REVEALED = "roulette.blind.revealed"
EVENT_ROUND_ENDED = "roulette.round.ended"
EVENT_CHALLENGE_STARTED = "challenge.started"
EVENT_CHALLENGE_COMPLETED = "challenge.completed"
EVENT_CHALLENGE_ABORTED = "challenge.aborted"
EVENT_CHECKIN_CREATED = "checkin.created"
EVENT_MESSAGE_CREATED = "message.created"
EVENT_DATE_NIGHT_PROPOSED = "datenight.proposed"
EVENT_PITCH_PROPOSED = "pitch.proposed"
EVENT_CAPSULE_SEALED = "capsule.sealed"
EVENT_CAPSULE_READY = "capsule.ready"
EVENT_CAPSULE_OPENED = "capsule.opened"
EVENT_CAPSULE_REVOKED = "capsule.revoked"
EVENT_DEAL_PROPOSED = "roulette.deal.proposed"
EVENT_MISSION_PROPOSED = "mission.proposed"
EVENT_MISSION_ACCEPTED = "mission.accepted"
EVENT_MISSION_DECLINED = "mission.declined"
EVENT_MISSION_COMPLETED = "mission.completed"
EVENT_DEAL_REVEALED = "roulette.deal.revealed"
EVENT_DEAL_DECLINED = "roulette.deal.declined"
EVENT_DEAL_EXPIRED = "roulette.deal.expired"
EVENT_DEAL_CANCELLED = "roulette.deal.cancelled"
EVENT_DATE_NIGHT_ACCEPTED = "datenight.accepted"
EVENT_DATE_NIGHT_DECLINED = "datenight.declined"
EVENT_DATE_NIGHT_CANCELLED = "datenight.cancelled"
EVENT_PITCH_ACCEPTED = "pitch.accepted"
EVENT_PITCH_DECLINED = "pitch.declined"
EVENT_PITCH_CANCELLED = "pitch.cancelled"
EVENT_BREAK_GLASS_ACCESS = "break_glass.access"
EVENT_TALK_INVITED = "talk.invited"
EVENT_TALK_ACCEPTED = "talk.accepted"
EVENT_TALK_DECLINED = "talk.declined"
EVENT_TALK_CANCELLED = "talk.cancelled"
EVENT_TALK_STARTED = "talk.started"
EVENT_TALK_ENDED = "talk.ended"
EVENT_SURPRISE_READY = "surprise.ready"
EVENT_PROFILE_COMPLETED = "profile.completed"
EVENT_PROFILE_REMINDER = "profile.reminder"

EVENT_CHOICES = (
    (EVENT_CLUBROOM_CREATED, "Clubraum gegründet"),
    (EVENT_MEMBER_JOINED, "Mitglied beigetreten"),
    (EVENT_MEMBER_REMOVED, "Mitglied entfernt"),
    (EVENT_WISH_CREATED, "Wunsch gestellt"),
    (EVENT_WISH_SHARED, "Wunsch geteilt"),
    (EVENT_WISH_DECIDED, "Wunsch-Entscheidung"),
    (EVENT_WISH_RESPONDED, "Wunsch beantwortet"),
    (EVENT_WISH_FULFILLED, "Wunsch erfüllt gemeldet"),
    (EVENT_WISH_CONFIRMED, "Wunsch bestätigt"),
    (EVENT_MATCH_RELEASED, "Match freigegeben"),
    (EVENT_ROUND_STARTED, "Séparée-Runde gestartet"),
    (EVENT_BLIND_ROUND_STARTED, "Blind-Runde gestartet"),
    (EVENT_BLIND_ANSWER, "Blind-Antwort abgegeben"),
    (EVENT_BLIND_BOUNDARY, "Blind-Grenze gesetzt"),
    (EVENT_BLIND_GUESS, "Blind-Tipp abgegeben"),
    (EVENT_BLIND_REVEALED, "Blind-Runde aufgelöst"),
    (EVENT_ROUND_ENDED, "Séparée-Runde beendet"),
    (EVENT_CHALLENGE_STARTED, "Challenge gestartet"),
    (EVENT_CHALLENGE_COMPLETED, "Challenge abgeschlossen"),
    (EVENT_CHALLENGE_ABORTED, "Challenge abgebrochen"),
    (EVENT_CHECKIN_CREATED, "Check-in"),
    (EVENT_MESSAGE_CREATED, "Nachricht"),
    (EVENT_DATE_NIGHT_PROPOSED, "DateNight vorgeschlagen"),
    (EVENT_PITCH_PROPOSED, "Pitch vorgeschlagen"),
    (EVENT_CAPSULE_SEALED, "Zeitkapsel versiegelt"),
    (EVENT_CAPSULE_READY, "Zeitkapsel bereit"),
    (EVENT_CAPSULE_OPENED, "Zeitkapsel geöffnet"),
    (EVENT_CAPSULE_REVOKED, "Zeitkapsel widerrufen"),
    (EVENT_DEAL_PROPOSED, "Séparée-Deal angeboten"),
    (EVENT_MISSION_PROPOSED, "Geheimer Auftrag angelegt"),
    (EVENT_MISSION_ACCEPTED, "Geheimer Auftrag angenommen"),
    (EVENT_MISSION_DECLINED, "Geheimer Auftrag abgelehnt"),
    (EVENT_MISSION_COMPLETED, "Geheimer Auftrag erledigt"),
    (EVENT_DEAL_REVEALED, "Séparée-Deal offenbart"),
    (EVENT_DEAL_DECLINED, "Séparée-Deal abgelehnt"),
    (EVENT_DEAL_EXPIRED, "Séparée-Deal abgelaufen"),
    (EVENT_DEAL_CANCELLED, "Séparée-Deal abgesagt"),
    (EVENT_DATE_NIGHT_ACCEPTED, "DateNight bestätigt"),
    (EVENT_DATE_NIGHT_DECLINED, "DateNight abgelehnt"),
    (EVENT_DATE_NIGHT_CANCELLED, "DateNight abgesagt"),
    (EVENT_PITCH_ACCEPTED, "Pitch bestätigt"),
    (EVENT_PITCH_DECLINED, "Pitch abgelehnt"),
    (EVENT_PITCH_CANCELLED, "Pitch abgesagt"),
    (EVENT_BREAK_GLASS_ACCESS, "Admin-Zugriff protokolliert"),
    (EVENT_TALK_INVITED, "Deep Talk geplant"),
    (EVENT_TALK_ACCEPTED, "Deep Talk angenommen"),
    (EVENT_TALK_DECLINED, "Deep Talk abgelehnt"),
    (EVENT_TALK_CANCELLED, "Deep Talk abgesagt"),
    (EVENT_TALK_STARTED, "Deep Talk gestartet"),
    (EVENT_TALK_ENDED, "Deep Talk beendet"),
    (EVENT_SURPRISE_READY, "Überraschung wartet"),
    (EVENT_PROFILE_COMPLETED, "Profil abgeschlossen"),
    (EVENT_PROFILE_REMINDER, "Erinnerung an den Startpunkt"),
)

SENSITIVE_METADATA_KEYS = frozenset(
    {
        "title",
        "body",
        "note",
        "answer",
        "answers",
        "safe_word",
        "email",
        "token",
        "reason",
    }
)


def sanitize_metadata(metadata: dict | None) -> dict:
    if not metadata:
        return {}
    return {key: value for key, value in metadata.items() if key not in SENSITIVE_METADATA_KEYS}


class FeedEvent(TimestampedModel, SoftDeleteModel):
    clubroom = models.ForeignKey(Clubroom, on_delete=models.CASCADE, related_name="feed_events")
    event_type = models.CharField(max_length=48, choices=EVENT_CHOICES)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="feed_events",
    )
    target_type = models.CharField(max_length=64, blank=True)
    target_id = models.CharField(max_length=64, blank=True)
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        verbose_name = "Logbuch-Eintrag"
        verbose_name_plural = "Logbuch-Einträge"
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(fields=["clubroom", "-created_at"]),
            models.Index(fields=["clubroom", "event_type"]),
        ]

    def __str__(self) -> str:
        return f"{self.get_event_type_display()} ({self.clubroom_id})"

    def soft_delete(self):
        from django.utils import timezone

        self.metadata = {}
        self.deleted_at = timezone.now()
        self.save(update_fields=["metadata", "deleted_at", "updated_at"])


PROVIDER_WHATSAPP = "whatsapp"
PROVIDER_TELEGRAM = "telegram"
PROVIDER_SIGNAL = "signal"
PROVIDER_ELEMENT = "element"
PROVIDER_GOTIFY = "gotify"

PROVIDER_CHOICES = (
    (PROVIDER_WHATSAPP, "WhatsApp Cloud API"),
    (PROVIDER_TELEGRAM, "Telegram Bot"),
    (PROVIDER_SIGNAL, "Signal (signal-cli REST)"),
    (PROVIDER_ELEMENT, "Element/Matrix"),
    (PROVIDER_GOTIFY, "Gotify"),
)

DELIVERY_PERSONAL = "personal"
DELIVERY_GROUP = "group"
DELIVERY_CHOICES = (
    (DELIVERY_PERSONAL, "Persönlicher Kanal"),
    (DELIVERY_GROUP, "Gemeinsame Clubraum-Gruppe"),
)


class NotificationChannel(TimestampedModel):
    clubroom = models.ForeignKey(
        Clubroom, on_delete=models.CASCADE, related_name="notification_channels"
    )
    provider = models.CharField(max_length=16, choices=PROVIDER_CHOICES)
    label = models.CharField(max_length=80)
    delivery_mode = models.CharField(
        max_length=16, choices=DELIVERY_CHOICES, default=DELIVERY_PERSONAL
    )
    event_categories = models.JSONField(default=list, blank=True)
    config = EncryptedTextField(blank=True)
    is_enabled = models.BooleanField(default=False)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="created_notification_channels",
    )

    class Meta:
        verbose_name = "Benachrichtigungskanal"
        verbose_name_plural = "Benachrichtigungskanäle"
        ordering = ["clubroom", "provider", "label"]
        constraints = [
            models.UniqueConstraint(
                fields=["clubroom", "label"], name="unique_channel_label_per_clubroom"
            ),
            models.UniqueConstraint(
                fields=["clubroom"],
                condition=models.Q(delivery_mode="group"),
                name="unique_group_channel_per_clubroom",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.get_provider_display()} – {self.label}"

    def get_config(self) -> dict:
        import json

        try:
            value = json.loads(self.config or "{}")
        except (TypeError, ValueError):
            return {}
        return value if isinstance(value, dict) else {}

    def set_config(self, value: dict) -> None:
        import json

        self.config = json.dumps(value, ensure_ascii=False)


class NotificationSubscription(TimestampedModel):
    channel = models.ForeignKey(
        NotificationChannel, on_delete=models.CASCADE, related_name="subscriptions"
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notification_subscriptions",
    )
    destination = EncryptedTextField(blank=True)
    is_enabled = models.BooleanField(default=True)

    class Meta:
        verbose_name = "Push-Abonnement"
        verbose_name_plural = "Push-Abonnements"
        constraints = [
            models.UniqueConstraint(
                fields=["channel", "user"], name="unique_subscription_per_channel"
            )
        ]

    def __str__(self) -> str:
        return f"{self.user} – {self.channel}"


class PersonalNotificationChannel(TimestampedModel):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="personal_notification_channels",
    )
    provider = models.CharField(max_length=16, choices=PROVIDER_CHOICES)
    label = models.CharField(max_length=80)
    config = EncryptedTextField(blank=True)
    is_enabled = models.BooleanField(default=True)

    class Meta:
        verbose_name = "Persönlicher Push-Kanal"
        verbose_name_plural = "Persönliche Push-Kanäle"
        ordering = ["provider", "label"]
        constraints = [
            models.UniqueConstraint(fields=["user", "label"], name="unique_personal_channel_label")
        ]

    def __str__(self) -> str:
        return f"{self.get_provider_display()} – {self.label}"

    def get_config(self) -> dict:
        import json

        try:
            value = json.loads(self.config or "{}")
        except (TypeError, ValueError):
            return {}
        return value if isinstance(value, dict) else {}

    def set_config(self, value: dict) -> None:
        import json

        self.config = json.dumps(value, ensure_ascii=False)


class NotificationPreference(TimestampedModel):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notification_preferences",
    )
    clubroom = models.ForeignKey(
        Clubroom, on_delete=models.CASCADE, related_name="notification_preferences"
    )
    event_type = models.CharField(max_length=48, choices=EVENT_CHOICES)
    channel = models.CharField(
        max_length=16,
        choices=(
            ("inapp", "In-App"),
            ("email", "E-Mail"),
            ("telegram", "Telegram"),
            ("whatsapp", "WhatsApp"),
            ("element", "Element"),
            ("signal", "Signal"),
            ("gotify", "Gotify"),
            ("webpush", "Web-Push"),
        ),
        default="inapp",
    )
    enabled = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "clubroom", "event_type", "channel"],
                name="unique_notification_preference",
            )
        ]

    def __str__(self) -> str:
        return f"{self.user} {self.event_type}/{self.channel}"


def notification_allowed(user, clubroom, event_type, channel) -> bool:
    preference = NotificationPreference.objects.filter(
        user=user, clubroom=clubroom, event_type=event_type, channel=channel
    ).first()
    if channel == "email":
        return bool(preference and preference.enabled)
    return True if preference is None else preference.enabled


class Notification(TimestampedModel):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notifications",
    )
    clubroom = models.ForeignKey(
        Clubroom,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="notifications",
    )
    event_type = models.CharField(max_length=48, choices=EVENT_CHOICES)
    queued_during_safe_mode = models.BooleanField(default=False)
    external_suppressed = models.BooleanField(default=False)
    shared_email_fallback = models.BooleanField(default=False)
    inapp_suppressed = models.BooleanField(default=False)
    delivered_at = models.DateTimeField(null=True, blank=True)
    link_path = models.CharField(max_length=255, blank=True)
    seen_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "Benachrichtigung"
        verbose_name_plural = "Benachrichtigungen"
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(fields=["user", "delivered_at"]),
            models.Index(fields=["user", "seen_at"]),
        ]

    def __str__(self) -> str:
        return f"{self.get_event_type_display()} für {self.user_id}"

    def mark_delivered(self):
        from django.utils import timezone

        self.delivered_at = timezone.now()
        self.save(update_fields=["delivered_at", "updated_at"])

    @property
    def is_delivered(self) -> bool:
        return self.delivered_at is not None
