from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.clubroom.models import Clubroom
from apps.core.models import TimestampedModel

BATCH_RUNNING = "running"
BATCH_SUCCEEDED = "succeeded"
BATCH_PARTIAL = "partial"
BATCH_FAILED = "failed"
BATCH_STATUS_CHOICES = (
    (BATCH_RUNNING, "Läuft"),
    (BATCH_SUCCEEDED, "Erfolgreich"),
    (BATCH_PARTIAL, "Teilweise erfolgreich"),
    (BATCH_FAILED, "Fehlgeschlagen"),
)

DRAFT_PENDING = "pending"
DRAFT_PUBLISHED = "published"
DRAFT_REJECTED = "rejected"
DRAFT_DUPLICATE = "duplicate"
DRAFT_FAILED = "failed"
DRAFT_STATUS_CHOICES = (
    (DRAFT_PENDING, "Zur Prüfung"),
    (DRAFT_PUBLISHED, "Freigegeben"),
    (DRAFT_REJECTED, "Abgelehnt"),
    (DRAFT_DUPLICATE, "Duplikat"),
    (DRAFT_FAILED, "Fehlgeschlagen"),
)


class ContentBatch(TimestampedModel):
    content_type = models.CharField(max_length=64)
    module = models.CharField(max_length=32)
    status = models.CharField(max_length=16, choices=BATCH_STATUS_CHOICES, default=BATCH_RUNNING)
    requested_count = models.PositiveSmallIntegerField(default=0)
    created_count = models.PositiveSmallIntegerField(default=0)
    rejected_count = models.PositiveSmallIntegerField(default=0)
    provider = models.CharField(max_length=64, blank=True)
    model_name = models.CharField(max_length=128, blank=True)
    prompt_version = models.CharField(max_length=32, blank=True)
    params = models.JSONField(default=dict, blank=True)
    error_summary = models.TextField(blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="content_batches",
    )

    class Meta:
        ordering = ["-created_at", "-id"]
        verbose_name = "Content-Batch"
        verbose_name_plural = "Content-Batches"

    def __str__(self) -> str:
        return f"{self.content_type} ({self.get_status_display()})"


class ContentDraft(TimestampedModel):
    batch = models.ForeignKey(
        ContentBatch,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="drafts",
    )
    content_type = models.CharField(max_length=64)
    module = models.CharField(max_length=32)
    payload = models.JSONField(default=dict, blank=True)
    normalized_text = models.TextField(blank=True)
    dedupe_key = models.CharField(max_length=64, db_index=True)
    status = models.CharField(max_length=16, choices=DRAFT_STATUS_CHOICES, default=DRAFT_PENDING)
    review_note = models.TextField(blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="reviewed_content_drafts",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    published_model = models.CharField(max_length=128, blank=True)
    published_object_id = models.PositiveBigIntegerField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(fields=["content_type", "status"]),
            models.Index(fields=["dedupe_key"]),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["content_type", "dedupe_key"],
                condition=models.Q(status__in=[DRAFT_PENDING, DRAFT_PUBLISHED]),
                name="unique_active_content_draft",
            )
        ]
        verbose_name = "Content-Vorschlag"
        verbose_name_plural = "Content-Vorschläge"

    def __str__(self) -> str:
        preview = self.payload.get("text") or self.payload.get("title") or self.dedupe_key
        return f"{self.content_type}: {str(preview)[:60]}"


class ContentUsage(TimestampedModel):
    clubroom = models.ForeignKey(
        Clubroom,
        on_delete=models.CASCADE,
        related_name="content_usages",
    )
    content_type = models.CharField(max_length=64)
    object_id = models.PositiveBigIntegerField()
    used_at = models.DateTimeField(default=timezone.now)
    period_key = models.CharField(max_length=32, blank=True, default="")
    context = models.CharField(max_length=64, blank=True)

    class Meta:
        ordering = ["-used_at", "-id"]
        indexes = [
            models.Index(fields=["clubroom", "content_type", "used_at"]),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["clubroom", "content_type", "period_key"],
                condition=~models.Q(period_key=""),
                name="unique_content_usage_period",
            )
        ]
        verbose_name = "Content-Nutzung"
        verbose_name_plural = "Content-Nutzungen"

    def __str__(self) -> str:
        return f"{self.content_type}:{self.object_id} ({self.clubroom_id})"
