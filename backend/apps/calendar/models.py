import hashlib
import secrets
from datetime import timedelta

from django.conf import settings
from django.db import models

from apps.clubroom.models import Clubroom
from apps.core.crypto import EncryptedTextField
from apps.core.models import TimestampedModel

KIND_EVENT = "event"
KIND_TASK = "task"
KIND_CHOICES = ((KIND_EVENT, "Termin"), (KIND_TASK, "Aufgabe"))

CATEGORY_DATE = "date"
CATEGORY_ADVENTURE = "abenteuer"
CATEGORY_RITUAL = "ritual"
CATEGORY_EVERYDAY = "alltag"
CATEGORY_REST = "erholung"
CATEGORY_TALK = "gespraech"
CATEGORY_OTHER = "sonstiges"
CATEGORY_CHOICES = (
    (CATEGORY_DATE, "Date"),
    (CATEGORY_ADVENTURE, "Abenteuer"),
    (CATEGORY_RITUAL, "Ritual"),
    (CATEGORY_EVERYDAY, "Alltag"),
    (CATEGORY_REST, "Erholung"),
    (CATEGORY_TALK, "Gespräch"),
    (CATEGORY_OTHER, "Sonstiges"),
)


class CalendarEntry(TimestampedModel):
    clubroom = models.ForeignKey(
        Clubroom, on_delete=models.CASCADE, related_name="calendar_entries"
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="calendar_entries",
    )
    kind = models.CharField(max_length=8, choices=KIND_CHOICES, default=KIND_EVENT)
    category = models.CharField(max_length=16, choices=CATEGORY_CHOICES, default=CATEGORY_EVERYDAY)
    title = models.CharField(max_length=160)
    description = EncryptedTextField(blank=True)
    start_at = models.DateTimeField()
    end_at = models.DateTimeField(null=True, blank=True)
    all_day = models.BooleanField(default=False)
    is_done = models.BooleanField(default=False)
    done_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "Kalendereintrag"
        verbose_name_plural = "Kalendereinträge"
        ordering = ["start_at", "id"]
        indexes = [models.Index(fields=["clubroom", "start_at"])]

    def __str__(self) -> str:
        return self.title


class CalendarFeedToken(TimestampedModel):
    clubroom = models.ForeignKey(
        Clubroom, on_delete=models.CASCADE, related_name="calendar_feed_tokens"
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="calendar_feed_tokens",
    )
    token_hash = models.CharField(max_length=64, unique=True)
    token_secret = EncryptedTextField(blank=True)
    include_details = models.BooleanField(default=False)
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["clubroom", "user"], name="unique_calendar_feed_per_user"
            )
        ]

    @classmethod
    def issue(cls, *, clubroom, user, include_details=False):
        raw = secrets.token_urlsafe(32)
        obj, _ = cls.objects.update_or_create(
            clubroom=clubroom,
            user=user,
            defaults={
                "token_hash": hashlib.sha256(raw.encode()).hexdigest(),
                "token_secret": raw,
                "include_details": include_details,
                "revoked_at": None,
            },
        )
        return obj, raw

    @staticmethod
    def hash(token: str) -> str:
        return hashlib.sha256(token.encode()).hexdigest()

    @property
    def is_active(self) -> bool:
        return self.revoked_at is None


STATUS_PROPOSED = "proposed"
STATUS_ACCEPTED = "accepted"
STATUS_DECLINED = "declined"
STATUS_CANCELLED = "cancelled"
STATUS_CHOICES = (
    (STATUS_PROPOSED, "Vorgeschlagen"),
    (STATUS_ACCEPTED, "Bestätigt"),
    (STATUS_DECLINED, "Abgelehnt"),
    (STATUS_CANCELLED, "Abgesagt"),
)


class DateNight(TimestampedModel):
    clubroom = models.ForeignKey(Clubroom, on_delete=models.CASCADE, related_name="date_nights")
    proposed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="proposed_date_nights",
    )
    scheduled_for = models.DateTimeField()
    motto = models.CharField(max_length=160)
    category = models.CharField(max_length=16, choices=CATEGORY_CHOICES, default=CATEGORY_DATE)
    note = EncryptedTextField(blank=True)
    status = models.CharField(max_length=12, choices=STATUS_CHOICES, default=STATUS_PROPOSED)
    responded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="responded_date_nights",
    )
    responded_at = models.DateTimeField(null=True, blank=True)
    calendar_entry = models.ForeignKey(
        CalendarEntry,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="date_nights",
    )

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"DateNight: {self.motto}"


KIND_WEEKEND = "weekend"
KIND_THEME_WEEK = "theme_week"
KIND_ADVENT = "advent"
KIND_CHOICES = (
    (KIND_WEEKEND, "Wochenend-Überraschung"),
    (KIND_THEME_WEEK, "Themenwoche"),
    (KIND_ADVENT, "Adventskalender"),
)

STATUS_ACTIVE = "active"
STATUS_COMPLETED = "completed"
STATUS_CANCELLED = "cancelled"
EVENT_STATUS_CHOICES = (
    (STATUS_ACTIVE, "Aktiv"),
    (STATUS_COMPLETED, "Abgeschlossen"),
    (STATUS_CANCELLED, "Pausiert"),
)

PROMPT_CATEGORY_SECRET = "geheimnis"
PROMPT_CATEGORY_MEMORY = "erinnerung"
PROMPT_CATEGORY_BOUNDARY = "grenze"
PROMPT_CATEGORY_APPRECIATION = "wertschaetzung"
PROMPT_CATEGORY_CURIOSITY = "neugier"
PROMPT_CATEGORY_RITUAL = "ritual"
PROMPT_CATEGORY_GRATITUDE = "dankbarkeit"
PROMPT_CATEGORY_LIGHTNESS = "leichtigkeit"
PROMPT_CATEGORY_CHOICES = (
    (PROMPT_CATEGORY_SECRET, "Geheimnis"),
    (PROMPT_CATEGORY_MEMORY, "Erinnerung"),
    (PROMPT_CATEGORY_BOUNDARY, "Grenze"),
    (PROMPT_CATEGORY_APPRECIATION, "Wertschätzung"),
    (PROMPT_CATEGORY_CURIOSITY, "Neugier"),
    (PROMPT_CATEGORY_RITUAL, "Gemeinsames Ritual"),
    (PROMPT_CATEGORY_GRATITUDE, "Dankbarkeit"),
    (PROMPT_CATEGORY_LIGHTNESS, "Leichtigkeit"),
)
PROMPT_CATEGORY_KEYS = tuple(key for key, _ in PROMPT_CATEGORY_CHOICES)
PROMPT_CATEGORY_LABELS = dict(PROMPT_CATEGORY_CHOICES)

THEME_NAEHE = "naehe"
THEME_ERINNERUNG = "erinnerung"
THEME_NEUGIER = "neugier"
THEME_GRENZEN = "grenzen"
THEME_GESTEN = "gesten"
THEME_CHOICES = (
    (THEME_NAEHE, "Woche der Nähe"),
    (THEME_ERINNERUNG, "Woche der Erinnerungen"),
    (THEME_NEUGIER, "Woche der Neugier"),
    (THEME_GRENZEN, "Woche der Grenzen"),
    (THEME_GESTEN, "Woche der kleinen Gesten"),
)
THEME_KEYS = tuple(key for key, _ in THEME_CHOICES)
THEME_LABELS = dict(THEME_CHOICES)


class SurprisePrompt(TimestampedModel):
    family_key = models.CharField(max_length=80, db_index=True)
    category = models.CharField(max_length=24, choices=PROMPT_CATEGORY_CHOICES)
    themes = models.JSONField(default=list, blank=True)
    title = models.CharField(max_length=120)
    text = models.CharField(max_length=400, unique=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["family_key", "id"]
        verbose_name = "Überraschungs-Aufgabe"
        verbose_name_plural = "Überraschungs-Aufgaben"

    def __str__(self) -> str:
        return self.title


class SurpriseEvent(TimestampedModel):
    clubroom = models.ForeignKey(Clubroom, on_delete=models.CASCADE, related_name="surprise_events")
    kind = models.CharField(max_length=16, choices=KIND_CHOICES, default=KIND_WEEKEND)
    theme = models.CharField(max_length=32, blank=True)
    title = models.CharField(max_length=160)
    start_date = models.DateField()
    end_date = models.DateField()
    status = models.CharField(max_length=12, choices=EVENT_STATUS_CHOICES, default=STATUS_ACTIVE)
    is_system = models.BooleanField(default=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="surprise_events",
    )

    class Meta:
        ordering = ["start_date", "id"]
        verbose_name = "Überraschungs-Event"
        verbose_name_plural = "Überraschungs-Events"
        constraints = [
            models.UniqueConstraint(
                fields=["clubroom"],
                condition=models.Q(status=STATUS_ACTIVE),
                name="unique_active_surprise_event_per_clubroom",
            ),
            models.UniqueConstraint(
                fields=["clubroom", "kind", "start_date"],
                condition=models.Q(is_system=True),
                name="unique_system_surprise_event",
            ),
        ]

    def __str__(self) -> str:
        return self.title

    @property
    def theme_label(self) -> str:
        if self.kind == KIND_WEEKEND:
            return PROMPT_CATEGORY_LABELS.get(self.theme, "")
        if self.kind == KIND_THEME_WEEK:
            return THEME_LABELS.get(self.theme, self.theme)
        return "Adventszeit"

    @property
    def accent_name(self) -> str:
        if self.kind == KIND_ADVENT:
            return "advent"
        if self.kind == KIND_WEEKEND:
            return "weekend"
        return "theme"

    def door_date(self, day):
        return self.start_date + timedelta(days=day - 1)


class SurpriseDoor(TimestampedModel):
    event = models.ForeignKey(SurpriseEvent, on_delete=models.CASCADE, related_name="doors")
    day = models.PositiveSmallIntegerField()
    title = models.CharField(max_length=120)
    content = EncryptedTextField()
    category = models.CharField(max_length=24, choices=PROMPT_CATEGORY_CHOICES, blank=True)
    prompt_family = models.CharField(max_length=80, blank=True)
    source_prompt = models.ForeignKey(
        SurprisePrompt,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="doors",
    )
    opened_at = models.DateTimeField(null=True, blank=True)
    opened_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="opened_surprise_doors",
    )
    skipped_at = models.DateTimeField(null=True, blank=True)
    skipped_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="skipped_surprise_doors",
    )
    notified_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["day"]
        constraints = [
            models.UniqueConstraint(fields=["event", "day"], name="unique_surprise_door_day")
        ]
        verbose_name = "Überraschungs-Türchen"
        verbose_name_plural = "Überraschungs-Türchen"

    def __str__(self) -> str:
        return f"{self.event.title} – Tür {self.day}"

    @property
    def available_on(self):
        return self.event.door_date(self.day)

    def is_available(self, today=None):
        from django.utils import timezone

        today = today or timezone.localdate()
        return today >= self.available_on


class SurprisePause(TimestampedModel):
    clubroom = models.ForeignKey(Clubroom, on_delete=models.CASCADE, related_name="surprise_pauses")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="surprise_pauses",
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["clubroom", "user"], name="unique_surprise_pause_per_user"
            )
        ]
        verbose_name = "Überraschungs-Pause"
        verbose_name_plural = "Überraschungs-Pausen"

    def __str__(self) -> str:
        return f"{self.clubroom} · {self.user}"
