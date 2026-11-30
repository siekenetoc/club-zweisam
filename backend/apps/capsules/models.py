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
    unlock_at = models.DateTimeField()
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
        return not self.is_opened and not self.is_revoked and timezone.now() < self.unlock_at

    @property
    def is_openable(self) -> bool:
        return not self.is_opened and not self.is_revoked and timezone.now() >= self.unlock_at
