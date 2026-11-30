from django.conf import settings
from django.db import models

from apps.clubroom.models import Clubroom
from apps.core.crypto import EncryptedTextField
from apps.core.models import TimestampedModel
from apps.preferences.models import POLARITY_CHOICES

TARGET_SEPAREE = "separee"
TARGET_PREFERENCES = "preferences"
TARGET_CHOICES = (
    (TARGET_SEPAREE, "Séparée"),
    (TARGET_PREFERENCES, "Vorlieben"),
)

STATUS_PENDING = "pending"
STATUS_ACCEPTED = "accepted"
STATUS_REJECTED = "rejected"
STATUS_DEFERRED = "deferred"
STATUS_CHOICES = (
    (STATUS_PENDING, "Offen"),
    (STATUS_ACCEPTED, "Angenommen"),
    (STATUS_REJECTED, "Verworfen"),
    (STATUS_DEFERRED, "Für später"),
)

DECISION_ACCEPT = "accept"
DECISION_REJECT = "reject"
DECISION_DEFER = "defer"
DECISION_CHOICES = (
    (DECISION_ACCEPT, "Annehmen"),
    (DECISION_REJECT, "Ablehnen"),
    (DECISION_DEFER, "Später"),
)


class QuestionProposal(TimestampedModel):
    clubroom = models.ForeignKey(
        Clubroom, on_delete=models.CASCADE, related_name="question_proposals"
    )
    proposed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="question_proposals",
    )
    target = models.CharField(max_length=16, choices=TARGET_CHOICES)
    text = EncryptedTextField()
    polarity = models.CharField(max_length=8, choices=POLARITY_CHOICES, blank=True)
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default=STATUS_PENDING)
    decided_at = models.DateTimeField(null=True, blank=True)
    accepted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "Fragenvorschlag"
        verbose_name_plural = "Fragenvorschläge"
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["clubroom", "target", "status"])]

    def __str__(self) -> str:
        return f"{self.get_target_display()}: {self.text[:50]}"


class ProposalDecision(TimestampedModel):
    proposal = models.ForeignKey(
        QuestionProposal, on_delete=models.CASCADE, related_name="decisions"
    )
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="proposal_decisions",
    )
    decision = models.CharField(max_length=16, choices=DECISION_CHOICES)

    class Meta:
        verbose_name = "Vorschlagsentscheidung"
        verbose_name_plural = "Vorschlagsentscheidungen"
        constraints = [
            models.UniqueConstraint(
                fields=["proposal", "owner"], name="unique_proposal_owner_decision"
            )
        ]

    def __str__(self) -> str:
        return f"{self.proposal_id}: {self.owner} → {self.get_decision_display()}"
