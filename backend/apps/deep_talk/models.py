from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.clubroom.models import Clubroom
from apps.core.crypto import EncryptedTextField
from apps.core.models import TimestampedModel

MODE_TALK = "talk"
MODE_REPAIR = "repair"
MODE_CRISIS = "crisis"

MODE_CHOICES = (
    (MODE_TALK, "Gespräch"),
    (MODE_REPAIR, "Konflikt klären"),
    (MODE_CRISIS, "Krisenmodus"),
)

MODE_LABELS = dict(MODE_CHOICES)

INVITATION_MODE_CHOICES = (
    (MODE_TALK, MODE_LABELS[MODE_TALK]),
    (MODE_REPAIR, MODE_LABELS[MODE_REPAIR]),
)

INVITATION_PROPOSED = "proposed"
INVITATION_ACCEPTED = "accepted"
INVITATION_OPENED = "opened"
INVITATION_DECLINED = "declined"
INVITATION_CANCELLED = "cancelled"
INVITATION_STATUS_CHOICES = (
    (INVITATION_PROPOSED, "Vorgeschlagen"),
    (INVITATION_ACCEPTED, "Angenommen"),
    (INVITATION_OPENED, "Geöffnet"),
    (INVITATION_DECLINED, "Abgelehnt"),
    (INVITATION_CANCELLED, "Abgesagt"),
)

INVITATION_STATUS_LABELS = dict(INVITATION_STATUS_CHOICES)

PARTICIPANT_OWNER = "owner"
PARTICIPANT_ACCOMPANIST = "accompanist"
PARTICIPANT_ROLE_CHOICES = (
    (PARTICIPANT_OWNER, "Hauptmitglied"),
    (PARTICIPANT_ACCOMPANIST, "Begleitung"),
)

TALK_PROMPTS = (
    "Was möchtest du sagen, ohne unterbrochen zu werden?",
    "Was brauchst du gerade von mir?",
    "Wann hast du dich zuletzt gesehen gefühlt?",
    "Welche Erwartung hast du an dieses Gespräch?",
    "Was möchtest du nicht hören?",
    "Was wäre ein gutes Ende für dieses Gespräch?",
)

REPAIR_PROMPTS = (
    "Was hat dich verletzt – ohne Bewertung?",
    "Was brauchst du, um dich wieder sicher zu fühlen?",
    "Welchen Anteil übernehme ich?",
    "Was hilft dir, mir wieder zu vertrauen?",
    "Was sollten wir beim nächsten Mal anders machen?",
    "Was ist ein kleiner nächster Schritt?",
)

PROMPTS_BY_MODE = {
    MODE_TALK: TALK_PROMPTS,
    MODE_REPAIR: REPAIR_PROMPTS,
    MODE_CRISIS: (),
}

PROMPT_MODE_CHOICES = (
    (MODE_TALK, MODE_LABELS[MODE_TALK]),
    (MODE_REPAIR, MODE_LABELS[MODE_REPAIR]),
)


class DeepTalkPrompt(TimestampedModel):
    mode = models.CharField(max_length=16, choices=PROMPT_MODE_CHOICES)
    text = models.CharField(max_length=200)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["mode", "id"]
        verbose_name = "Deep-Talk-Leitfrage"
        verbose_name_plural = "Deep-Talk-Leitfragen"

    def __str__(self) -> str:
        return self.text


class TalkSession(TimestampedModel):
    clubroom = models.ForeignKey(Clubroom, on_delete=models.CASCADE, related_name="talk_sessions")
    mode = models.CharField(max_length=16, choices=MODE_CHOICES)
    started_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="started_talk_sessions",
    )
    started_at = models.DateTimeField(default=timezone.now)
    ended_at = models.DateTimeField(null=True, blank=True)
    timeout_at = models.DateTimeField(null=True, blank=True)
    timeout_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="triggered_talk_timeouts",
    )

    class Meta:
        verbose_name = "Deep-Talk-Sitzung"
        verbose_name_plural = "Deep-Talk-Sitzungen"
        ordering = ["-started_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["clubroom", "mode"],
                condition=models.Q(ended_at__isnull=True),
                name="unique_active_talk_session_per_mode",
            )
        ]

    def __str__(self) -> str:
        return f"{self.get_mode_display()} ({self.clubroom_id})"

    @property
    def is_active(self) -> bool:
        return self.ended_at is None

    @property
    def is_paused(self) -> bool:
        return self.timeout_at is not None


class TalkInvitation(TimestampedModel):
    clubroom = models.ForeignKey(
        Clubroom, on_delete=models.CASCADE, related_name="talk_invitations"
    )
    proposed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="proposed_talk_invitations",
    )
    mode = models.CharField(max_length=16, choices=INVITATION_MODE_CHOICES)
    scheduled_for = models.DateTimeField()
    note = EncryptedTextField(blank=True)
    status = models.CharField(
        max_length=16, choices=INVITATION_STATUS_CHOICES, default=INVITATION_PROPOSED
    )
    responded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="responded_talk_invitations",
    )
    responded_at = models.DateTimeField(null=True, blank=True)
    calendar_entry = models.ForeignKey(
        "calendar.CalendarEntry",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="talk_invitations",
    )
    session = models.ForeignKey(
        TalkSession,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="invitations",
    )
    accompanists = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        blank=True,
        related_name="talk_invitations_as_accompanist",
    )

    class Meta:
        verbose_name = "Deep-Talk-Einladung"
        verbose_name_plural = "Deep-Talk-Einladungen"
        ordering = ["scheduled_for", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["clubroom", "mode"],
                condition=models.Q(status__in=[INVITATION_PROPOSED, INVITATION_ACCEPTED]),
                name="unique_open_talk_invitation_per_mode",
            )
        ]

    def __str__(self) -> str:
        return f"{self.get_mode_display()} ({self.clubroom_id})"

    @property
    def is_open(self) -> bool:
        return self.status in {INVITATION_PROPOSED, INVITATION_ACCEPTED}

    @property
    def is_overdue(self) -> bool:
        return self.is_open and self.scheduled_for < timezone.now()


class TalkParticipant(TimestampedModel):
    session = models.ForeignKey(TalkSession, on_delete=models.CASCADE, related_name="participants")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="talk_participations",
    )
    role = models.CharField(max_length=16, choices=PARTICIPANT_ROLE_CHOICES)
    invited_at = models.DateTimeField(default=timezone.now)
    joined_at = models.DateTimeField(null=True, blank=True)
    last_seen_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "Deep-Talk-Teilnahme"
        verbose_name_plural = "Deep-Talk-Teilnahmen"
        ordering = ["invited_at", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["session", "user"],
                name="unique_talk_participant",
            )
        ]
        indexes = [models.Index(fields=["session", "last_seen_at"])]

    def __str__(self) -> str:
        return f"{self.user} – {self.session_id}"

    @property
    def is_present(self) -> bool:
        return bool(self.last_seen_at and (timezone.now() - self.last_seen_at).total_seconds() < 60)


class TalkNote(TimestampedModel):
    session = models.ForeignKey(TalkSession, on_delete=models.CASCADE, related_name="notes")
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="talk_notes",
    )
    text = EncryptedTextField()
    deleted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "Deep-Talk-Notiz"
        verbose_name_plural = "Deep-Talk-Notizen"
        ordering = ["created_at"]

    def __str__(self) -> str:
        return self.text[:60]


class TalkPrompt(models.Model):
    session = models.ForeignKey(TalkSession, on_delete=models.CASCADE, related_name="prompts")
    text = models.TextField()
    answered = models.BooleanField(default=False)

    class Meta:
        verbose_name = "Leitfrage"
        verbose_name_plural = "Leitfragen"
        ordering = ["id"]

    def __str__(self) -> str:
        return self.text[:60]
