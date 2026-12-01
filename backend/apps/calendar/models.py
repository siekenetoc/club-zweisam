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
CATEGORY_CHOICES = (
    (CATEGORY_DATE, "Date"),
    (CATEGORY_ADVENTURE, "Abenteuer"),
    (CATEGORY_RITUAL, "Ritual"),
    (CATEGORY_EVERYDAY, "Alltag"),
    (CATEGORY_REST, "Erholung"),
    (CATEGORY_TALK, "Gespräch"),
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


class AdventCalendar(TimestampedModel):
    clubroom = models.ForeignKey(
        Clubroom, on_delete=models.CASCADE, related_name="advent_calendars"
    )
    title = models.CharField(max_length=160)
    start_date = models.DateField()
    length = models.PositiveSmallIntegerField(default=7)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="advent_calendars"
    )

    class Meta:
        ordering = ["start_date", "id"]
        verbose_name = "Adventskalender"
        verbose_name_plural = "Adventskalender"

    def __str__(self) -> str:
        return self.title


class AdventDoor(TimestampedModel):
    calendar = models.ForeignKey(AdventCalendar, on_delete=models.CASCADE, related_name="doors")
    day = models.PositiveSmallIntegerField()
    title = models.CharField(max_length=120)
    content = EncryptedTextField()
    opened_at = models.DateTimeField(null=True, blank=True)
    opened_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="opened_advent_doors",
    )

    class Meta:
        ordering = ["day"]
        constraints = [
            models.UniqueConstraint(fields=["calendar", "day"], name="unique_advent_door_day")
        ]
        verbose_name = "Adventskalender-Türchen"
        verbose_name_plural = "Adventskalender-Türchen"

    def __str__(self) -> str:
        return f"{self.calendar.title} – Tür {self.day}"

    def is_available(self, today=None):
        from django.utils import timezone

        today = today or timezone.localdate()
        return today >= self.calendar.start_date + timedelta(days=self.day - 1)
