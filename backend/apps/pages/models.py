from django.conf import settings
from django.core.validators import MaxLengthValidator
from django.db import models
from django.utils import timezone

from apps.core.crypto import EncryptedTextField
from apps.core.models import TimestampedModel


class StaticPage(TimestampedModel):
    slug = models.SlugField(max_length=80, unique=True)
    title = models.CharField(max_length=160)
    content_html = models.TextField()
    is_published = models.BooleanField(default=True)
    seo_title = models.CharField(max_length=70, blank=True, validators=[MaxLengthValidator(70)])
    seo_description = models.CharField(
        max_length=170, blank=True, validators=[MaxLengthValidator(170)]
    )
    og_image = models.CharField(max_length=300, blank=True)
    is_seo_indexable = models.BooleanField(default=False)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="updated_static_pages",
    )

    class Meta:
        verbose_name = "Statische Seite"
        verbose_name_plural = "Statische Seiten"
        ordering = ["slug"]

    def __str__(self) -> str:
        return self.title

    @property
    def media_items(self):
        return self.media_items_rel.all()


class PageMedia(TimestampedModel):
    page = models.ForeignKey(StaticPage, on_delete=models.CASCADE, related_name="media_items_rel")
    file = models.ImageField(upload_to="pages/")
    alt_text = models.CharField(max_length=200, blank=True)

    class Meta:
        verbose_name = "Seiten-Medium"
        verbose_name_plural = "Seiten-Medien"
        ordering = ["created_at", "id"]

    def __str__(self) -> str:
        return self.alt_text or self.file.name


class LandingSettings(models.Model):
    updated_at = models.DateTimeField(auto_now=True)
    hero_kicker = models.CharField(max_length=120, default="Privater Raum für zwei")
    hero_title = models.CharField(max_length=160, default="Der Raum steht.")
    hero_text = models.TextField(
        default=(
            "Club Zweisam ist ein geschützter Kommunikations- und Spielraum für Paare. "
            "Consent vor Spiel, Nein ist neutral, Geheimnis schützt."
        )
    )
    primary_cta_label = models.CharField(max_length=60, default="Clubraum gründen")
    primary_cta_url = models.CharField(max_length=300, default="/registrieren/")
    secondary_cta_label = models.CharField(max_length=60, default="Anmelden")
    secondary_cta_url = models.CharField(max_length=300, default="/anmelden/")
    seo_title = models.CharField(
        max_length=70,
        blank=True,
        validators=[MaxLengthValidator(70)],
        default="Club Zweisam – Geschützter Raum für eure Beziehung",
    )
    seo_description = models.CharField(
        max_length=170,
        blank=True,
        validators=[MaxLengthValidator(170)],
        default=(
            "Club Zweisam begleitet Paare durch Alltag, Nähe und schwierige "
            "Gespräche – mit Consent, Diskretion und optionaler Begleitung."
        ),
    )
    og_image = models.CharField(max_length=300, default="brand/og-default.png")
    rubrics_kicker = models.CharField(max_length=80, default="Vier Bereiche")
    rubrics_title = models.CharField(max_length=160, default="Vier Bereiche. Je vier Funktionen.")
    rubrics_intro = models.TextField(
        default=(
            "Alles, was ihr im Clubraum tun könnt, liegt in vier Bereichen – "
            "jeder mit vier Funktionen. So findet ihr schnell, was gerade passt."
        )
    )
    instagram_kicker = models.CharField(max_length=80, default="Auf Instagram")
    instagram_title = models.CharField(max_length=160, default="Einblicke von Instagram")
    instagram_intro = models.TextField(
        default=(
            "Einblicke, Gedanken und Momente, die wir auch auf Instagram teilen – "
            "direkt auf unserer Startseite."
        )
    )
    instagram_profile_url = models.CharField(
        max_length=300,
        blank=True,
        default="https://www.instagram.com/clubzweisam/",
    )

    class Meta:
        verbose_name = "Landing-Einstellungen"
        verbose_name_plural = "Landing-Einstellungen"

    def __str__(self) -> str:
        return "Landing-Einstellungen"

    @classmethod
    def load(cls):
        return cls.objects.get_or_create(pk=1)[0]


class InstagramConnection(models.Model):
    is_enabled = models.BooleanField(default=False)
    account_username = models.CharField(max_length=80, blank=True, default="clubzweisam")
    instagram_user_id = models.CharField(
        max_length=64,
        blank=True,
        help_text=(
            "Nur für Facebook-Graph-Tokens (System User): die numerische Instagram-Business-ID. "
            "Für Instagram-Login-Tokens leer lassen."
        ),
    )
    access_token = EncryptedTextField(blank=True)
    token_expires_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text=(
            "Nur für Instagram-Login-Tokens. Bei Facebook-Graph-System-User-Tokens leer lassen."
        ),
    )
    last_attempt_at = models.DateTimeField(null=True, blank=True)
    last_success_at = models.DateTimeField(null=True, blank=True)
    last_error = models.TextField(blank=True)

    class Meta:
        verbose_name = "Instagram-Verbindung"
        verbose_name_plural = "Instagram-Verbindungen"

    def __str__(self) -> str:
        return "Instagram-Verbindung"

    @classmethod
    def load(cls):
        return cls.objects.get_or_create(pk=1)[0]


class InstagramPost(models.Model):
    MEDIA_TYPE_IMAGE = "IMAGE"
    MEDIA_TYPE_CAROUSEL = "CAROUSEL_ALBUM"
    MEDIA_TYPE_VIDEO = "VIDEO"
    MEDIA_TYPE_REELS = "REELS"
    MEDIA_TYPE_CHOICES = (
        (MEDIA_TYPE_IMAGE, "Foto"),
        (MEDIA_TYPE_CAROUSEL, "Karussell"),
        (MEDIA_TYPE_VIDEO, "Video/Reel"),
        (MEDIA_TYPE_REELS, "Reel"),
    )

    instagram_id = models.CharField(max_length=64, unique=True)
    media_type = models.CharField(max_length=20, choices=MEDIA_TYPE_CHOICES)
    caption_excerpt = models.TextField(blank=True)
    permalink = models.URLField(max_length=500)
    posted_at = models.DateTimeField(db_index=True)
    image = models.ImageField(upload_to="pages/instagram/", max_length=255)
    alt_text = models.CharField(max_length=200, blank=True)
    is_visible = models.BooleanField(default=True)
    fetched_at = models.DateTimeField()

    class Meta:
        verbose_name = "Instagram-Beitrag"
        verbose_name_plural = "Instagram-Beiträge"
        ordering = ["-posted_at", "id"]

    def __str__(self) -> str:
        return f"Instagram-Beitrag {self.instagram_id}"

    @property
    def resolved_alt_text(self) -> str:
        if self.alt_text.strip():
            return self.alt_text.strip()
        posted = timezone.localtime(self.posted_at).strftime("%d.%m.%Y")
        return f"Vorschau des Instagram-Beitrags vom {posted}"


class LandingFaq(TimestampedModel):
    question = models.CharField(max_length=200)
    answer = models.TextField()
    answer_waitlist = models.TextField(blank=True)
    order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        verbose_name = "Landing-FAQ"
        verbose_name_plural = "Landing-FAQs"
        ordering = ["order", "id"]

    def __str__(self) -> str:
        return self.question

    def resolved_answer(self, registration_enabled=True) -> str:
        if not registration_enabled and self.answer_waitlist.strip():
            return self.answer_waitlist.strip()
        return self.answer.strip()


class LandingSection(TimestampedModel):
    title = models.CharField(max_length=160)
    body_html = models.TextField(blank=True)
    link_label = models.CharField(max_length=80, blank=True)
    link_url = models.CharField(max_length=300, blank=True)
    order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        verbose_name = "Landing-Bereich"
        verbose_name_plural = "Landing-Bereiche"
        ordering = ["order", "id"]

    def __str__(self) -> str:
        return self.title


class RubricCopy(TimestampedModel):
    slug = models.SlugField(max_length=32, unique=True)
    title = models.CharField(max_length=60, blank=True)
    claim = models.CharField(max_length=120, blank=True)
    description = models.CharField(max_length=220, blank=True)

    class Meta:
        verbose_name = "Rubrik-Texte"
        verbose_name_plural = "Rubrik-Texte"
        ordering = ["slug"]

    def __str__(self) -> str:
        return self.title or self.slug


class NavigationItem(TimestampedModel):
    LOCATION_HEADER = "header"
    LOCATION_FOOTER = "footer"
    LOCATION_CHOICES = (
        (LOCATION_HEADER, "Kopfmenü"),
        (LOCATION_FOOTER, "Fußzeile"),
    )

    label = models.CharField(max_length=80)
    url = models.CharField(max_length=300)
    location = models.CharField(max_length=16, choices=LOCATION_CHOICES, default=LOCATION_FOOTER)
    order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    requires_authentication = models.BooleanField(default=False)

    class Meta:
        verbose_name = "Menüeintrag"
        verbose_name_plural = "Menüeinträge"
        ordering = ["location", "order", "id"]

    def __str__(self) -> str:
        return f"{self.label} ({self.get_location_display()})"
