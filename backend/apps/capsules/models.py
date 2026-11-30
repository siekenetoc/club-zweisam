from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.clubroom.models import Clubroom
from apps.core.crypto import EncryptedTextField
from apps.core.models import TimestampedModel

KIND_LETTER = "letter"
KIND_NOTE = "note"
KIND_QUESTION = "question"
KIND_CHOICES = (
    (KIND_LETTER, "Brief"),
    (KIND_NOTE, "Notiz"),
    (KIND_QUESTION, "Frage"),
)

UNLOCK_DATE = "date"
UNLOCK_CONDITION = "condition"
UNLOCK_MODE_CHOICES = ((UNLOCK_DATE, "Datum"), (UNLOCK_CONDITION, "Bedingung"))

CONDITION_MANUAL = "manual"
CONDITION_CHECKIN_LOW = "checkin_low"
CONDITION_AFTER_CONFLICT = "after_conflict"
CONDITION_CHOICES = (
    (CONDITION_MANUAL, "Wenn ich bereit bin"),
    (CONDITION_CHECKIN_LOW, "Wenn mein Check-in niedrig ist"),
    (CONDITION_AFTER_CONFLICT, "Nach einem geklärten Konflikt"),
)

OPEN_VIA_UNLOCK = "unlock"
OPEN_VIA_CONDITION = "condition"
OPEN_VIA_OVERRIDE = "override"
OPEN_VIA_CHOICES = (
    (OPEN_VIA_UNLOCK, "Datum"),
    (OPEN_VIA_CONDITION, "Bedingung"),
    (OPEN_VIA_OVERRIDE, "Manuell"),
)


class TimeCapsule(TimestampedModel):
    clubroom = models.ForeignKey(Clubroom, on_delete=models.CASCADE, related_name="time_capsules")
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="authored_capsules",
    )
    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="received_capsules",
    )
    kind = models.CharField(max_length=16, choices=KIND_CHOICES, default=KIND_LETTER)
    content = EncryptedTextField()
    unlock_mode = models.CharField(max_length=12, choices=UNLOCK_MODE_CHOICES, default=UNLOCK_DATE)
    unlock_at = models.DateTimeField(null=True, blank=True)
    condition_type = models.CharField(
        max_length=24, choices=CONDITION_CHOICES, default=CONDITION_MANUAL
    )
    condition_threshold = models.PositiveSmallIntegerField(null=True, blank=True)
    condition_met_at = models.DateTimeField(null=True, blank=True)
    open_reason = models.CharField(max_length=12, choices=OPEN_VIA_CHOICES, blank=True)
    reason = EncryptedTextField(blank=True)
    opened_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    ready_notified_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["unlock_at", "id"]
        indexes = [models.Index(fields=["clubroom", "recipient", "unlock_at"])]
        verbose_name = "Zeitkapsel"
        verbose_name_plural = "Zeitkapseln"

    def __str__(self) -> str:
        return f"Zeitkapsel {self.pk} – {self.get_kind_display()}"

    @property
    def is_revoked(self) -> bool:
        return self.revoked_at is not None

    @property
    def is_opened(self) -> bool:
        return self.opened_at is not None

    @property
    def is_sealed(self) -> bool:
        return not self.is_opened and not self.is_revoked and not self.is_openable

    @property
    def is_openable(self) -> bool:
        if self.is_opened or self.is_revoked:
            return False
        if self.unlock_mode == UNLOCK_CONDITION:
            return self.condition_type == CONDITION_MANUAL or bool(self.condition_met_at)
        return self.unlock_at is not None and timezone.now() >= self.unlock_at

    @property
    def can_override(self) -> bool:
        return (
            not self.is_opened
            and not self.is_revoked
            and self.unlock_mode == UNLOCK_CONDITION
            and not self.is_openable
        )


class CapsuleConditionOptIn(TimestampedModel):
    clubroom = models.ForeignKey(
        Clubroom, on_delete=models.CASCADE, related_name="capsule_condition_opt_ins"
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="capsule_condition_opt_ins",
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["clubroom", "user"], name="unique_capsule_condition_opt_in"
            )
        ]
        verbose_name = "Kapsel-Bedingungs-Opt-in"
        verbose_name_plural = "Kapsel-Bedingungs-Opt-ins"

    def __str__(self) -> str:
        return f"{self.clubroom} – {self.user}"
