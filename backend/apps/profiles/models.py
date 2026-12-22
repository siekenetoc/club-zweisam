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

CATEGORY_CHOICES = (
    ("alltag", "Alltag & Routinen"),
    ("naehe", "Nähe & Berührung"),
    ("kommunikation", "Kommunikation"),
    ("zeit", "Gemeinsame Zeit"),
    ("werte", "Werte"),
    ("freizeit", "Freizeit"),
    ("streit", "Streit & Konflikt"),
    ("planung", "Planung & Erwartungen"),
)

MODE_SOLO = "solo"
MODE_TOGETHER = "together"
MODE_CHOICES = (
    (MODE_SOLO, "Jede Person für sich"),
    (MODE_TOGETHER, "Gemeinsam am Gerät"),
)


class TraitCatalogItem(TimestampedModel):
    key = models.SlugField(max_length=80, unique=True)
    label = models.CharField(max_length=120)
    polarity = models.CharField(max_length=8, choices=POLARITY_CHOICES)
    category = models.CharField(max_length=24, choices=CATEGORY_CHOICES)
    order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["polarity", "order", "label"]
        verbose_name = "Profil-Merkmal"
        verbose_name_plural = "Profil-Merkmale"

    def __str__(self) -> str:
        return self.label


class MemberProfile(TimestampedModel):
    clubroom = models.ForeignKey(Clubroom, on_delete=models.CASCADE, related_name="member_profiles")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="member_profiles",
    )
    communication_need = EncryptedTextField(blank=True)
    conflict_need = EncryptedTextField(blank=True)
    closeness_need = EncryptedTextField(blank=True)
    current_focus = EncryptedTextField(blank=True)
    daily_rhythm = EncryptedTextField(blank=True)
    profile_released_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["clubroom", "user"], name="unique_member_profile_per_clubroom"
            )
        ]
        verbose_name = "Mitgliedsprofil"
        verbose_name_plural = "Mitgliedsprofile"

    def __str__(self) -> str:
        return f"{self.user} – {self.clubroom}"


class ProfileTrait(TimestampedModel):
    clubroom = models.ForeignKey(Clubroom, on_delete=models.CASCADE, related_name="profile_traits")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="profile_traits",
    )
    polarity = models.CharField(max_length=8, choices=POLARITY_CHOICES)
    catalog_item = models.ForeignKey(
        TraitCatalogItem,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="selections",
    )
    custom_label = EncryptedTextField(blank=True)

    class Meta:
        ordering = ["polarity", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["clubroom", "user", "polarity", "catalog_item"],
                condition=models.Q(catalog_item__isnull=False),
                name="unique_profile_trait_catalog_item",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(catalog_item__isnull=False, custom_label="")
                    | models.Q(catalog_item__isnull=True) & ~models.Q(custom_label="")
                ),
                name="profile_trait_exactly_one_source",
            ),
        ]
        verbose_name = "Profil-Merkmal-Auswahl"
        verbose_name_plural = "Profil-Merkmal-Auswahlen"

    def __str__(self) -> str:
        return f"{self.user} – {self.label}"

    @property
    def label(self) -> str:
        if self.catalog_item_id:
            return self.catalog_item.label
        return self.custom_label


class OnboardingProgress(TimestampedModel):
    clubroom = models.ForeignKey(
        Clubroom, on_delete=models.CASCADE, related_name="onboarding_progress"
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="onboarding_progress",
    )
    mode = models.CharField(max_length=16, choices=MODE_CHOICES, default=MODE_SOLO)
    completed_steps = models.JSONField(default=list, blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    last_reminder_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["clubroom", "user"], name="unique_onboarding_progress_per_clubroom"
            )
        ]
        verbose_name = "Onboarding-Fortschritt"
        verbose_name_plural = "Onboarding-Fortschritte"

    def __str__(self) -> str:
        return f"{self.user} – {self.clubroom}"

    @property
    def is_complete(self) -> bool:
        return self.completed_at is not None

    def has_step(self, step: str) -> bool:
        return step in (self.completed_steps or [])
