from django.conf import settings
from django.db import models

from apps.clubroom.models import Clubroom
from apps.core.crypto import EncryptedTextField
from apps.core.models import TimestampedModel


class GratitudeEntry(TimestampedModel):
    clubroom = models.ForeignKey(
        Clubroom, on_delete=models.CASCADE, related_name="gratitude_entries"
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="gratitude_entries"
    )
    text = EncryptedTextField()

    class Meta:
        ordering = ["id"]
        verbose_name = "Danke-Eintrag"
        verbose_name_plural = "Danke-Einträge"

    def __str__(self) -> str:
        return f"{self.author} – {self.text[:40]}"
