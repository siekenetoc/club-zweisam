from django.db import models

from apps.core.crypto import EncryptedTextField


class WaitlistEntry(models.Model):
    STATUS_PENDING = "pending"
    STATUS_CONFIRMED = "confirmed"
    STATUS_UNSUBSCRIBED = "unsubscribed"
    STATUS_CHOICES = (
        (STATUS_PENDING, "Unbestätigt"),
        (STATUS_CONFIRMED, "Bestätigt"),
        (STATUS_UNSUBSCRIBED, "Abgemeldet"),
    )

    SOURCE_LANDING = "landing"
    SOURCE_SIGNUP = "signup_redirect"
    SOURCE_ADMIN = "admin"
    SOURCE_CHOICES = (
        (SOURCE_LANDING, "Landingpage"),
        (SOURCE_SIGNUP, "Registrierungsumleitung"),
        (SOURCE_ADMIN, "Verwaltung"),
    )

    email = models.EmailField(unique=True)
    name = EncryptedTextField()
    message = EncryptedTextField(blank=True)
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default=STATUS_PENDING)
    consent_at = models.DateTimeField()
    consent_version = models.CharField(max_length=32)
    consent_text = models.TextField()
    consent_ip = models.GenericIPAddressField(null=True, blank=True)
    consent_user_agent = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    confirmed_at = models.DateTimeField(null=True, blank=True)
    unsubscribed_at = models.DateTimeField(null=True, blank=True)
    confirmation_token_hash = models.CharField(max_length=64, blank=True, db_index=True)
    confirmation_expires_at = models.DateTimeField(null=True, blank=True)
    last_confirmation_sent_at = models.DateTimeField(null=True, blank=True)
    platform_notified_at = models.DateTimeField(null=True, blank=True)
    launch_notified_at = models.DateTimeField(null=True, blank=True)
    source = models.CharField(max_length=24, choices=SOURCE_CHOICES, default=SOURCE_LANDING)

    class Meta:
        verbose_name = "Wartelisten-Eintrag"
        verbose_name_plural = "Warteliste"
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return self.email

    def save(self, *args, **kwargs):
        self.email = self.email.strip().lower()
        super().save(*args, **kwargs)
