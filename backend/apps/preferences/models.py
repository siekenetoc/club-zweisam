from django.conf import settings
from django.db import models

from apps.clubroom.models import Clubroom
from apps.core.crypto import EncryptedTextField
from apps.core.models import TimestampedModel

POLARITY_LIKE = "like"
POLARITY_DISLIKE = "dislike"
POLARITY_CHOICES = (
    (POLARITY_LIKE, "Mag ich"),
    (POLARITY_DISLIKE, "Mag ich nicht"),
)


class PreferenceQuestion(TimestampedModel):
    key = models.SlugField(max_length=64, unique=True)
    text = models.CharField(max_length=200)
    polarity = models.CharField(max_length=8, choices=POLARITY_CHOICES, default=POLARITY_LIKE)
    is_active = models.BooleanField(default=True)
    clubroom = models.ForeignKey(
        Clubroom,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="preference_questions",
    )

    class Meta:
        ordering = ["id"]
        verbose_name = "Vorlieben-Frage"
        verbose_name_plural = "Vorlieben-Fragen"

    def __str__(self) -> str:
        return self.text


class PreferenceAnswer(TimestampedModel):
    clubroom = models.ForeignKey(
        Clubroom, on_delete=models.CASCADE, related_name="preference_answers"
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="preference_answers"
    )
    question = models.ForeignKey(
        PreferenceQuestion, on_delete=models.PROTECT, related_name="answers"
    )
    polarity = models.CharField(max_length=8, choices=POLARITY_CHOICES)
    answer = EncryptedTextField()

    class Meta:
        ordering = ["question_id"]
        constraints = [
            models.UniqueConstraint(
                fields=["clubroom", "user", "question"], name="unique_preference_answer"
            )
        ]
        verbose_name = "Vorliebe"
        verbose_name_plural = "Vorlieben"

    def __str__(self) -> str:
        return f"{self.user} – {self.question}"
