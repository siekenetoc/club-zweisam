from datetime import timedelta

from django import forms
from django.conf import settings
from django.contrib import admin
from django.utils import timezone
from django.utils.html import format_html

from apps.core.permissions import is_platform_admin
from apps.pages.models import (
    InstagramConnection,
    InstagramPost,
    LandingFaq,
    LandingSection,
    LandingSettings,
    NavigationItem,
    PageMedia,
    RubricCopy,
    StaticPage,
)


class TinyMCETextarea(forms.Textarea):
    def __init__(self, attrs=None):
        default_attrs = {"class": "tinymce-editor", "rows": 24}
        if attrs:
            default_attrs.update(attrs)
        super().__init__(default_attrs)

    class Media:
        js = (
            "dist/tinymce/tinymce.min.js",
            "js/tinymce-init.js",
        )


class StaticPageAdminForm(forms.ModelForm):
    class Meta:
        model = StaticPage
        fields = (
            "title",
            "slug",
            "content_html",
            "is_published",
            "seo_title",
            "seo_description",
            "og_image",
            "is_seo_indexable",
        )
        widgets = {"content_html": TinyMCETextarea()}


class PlatformAdminMixin:
    def has_module_permission(self, request):
        return is_platform_admin(request.user)

    def has_view_permission(self, request, obj=None):
        return is_platform_admin(request.user)

    def has_add_permission(self, request):
        return is_platform_admin(request.user)

    def has_change_permission(self, request, obj=None):
        return is_platform_admin(request.user)

    def has_delete_permission(self, request, obj=None):
        return is_platform_admin(request.user)


class PageMediaInline(admin.TabularInline):
    model = PageMedia
    extra = 1
    fields = ("file", "alt_text")

    def has_add_permission(self, request, obj=None):
        return is_platform_admin(request.user)

    def has_change_permission(self, request, obj=None):
        return is_platform_admin(request.user)

    def has_delete_permission(self, request, obj=None):
        return is_platform_admin(request.user)


@admin.register(StaticPage)
class StaticPageAdmin(PlatformAdminMixin, admin.ModelAdmin):
    form = StaticPageAdminForm
    inlines = [PageMediaInline]
    list_display = ("title", "slug", "is_published", "is_seo_indexable", "updated_at", "updated_by")
    list_filter = ("is_published", "is_seo_indexable")
    search_fields = ("title", "slug")
    readonly_fields = ("updated_at", "updated_by", "preview_link")
    prepopulated_fields = {"slug": ("title",)}

    def preview_link(self, obj):
        if obj.pk and obj.is_published:
            return format_html('<a href="/seite/{}/" target="_blank">Vorschau</a>', obj.slug)
        return "–"

    preview_link.short_description = "Vorschau"

    def save_model(self, request, obj, form, change):
        obj.updated_by = request.user
        super().save_model(request, obj, form, change)


class LandingSectionAdminForm(forms.ModelForm):
    class Meta:
        model = LandingSection
        fields = ("title", "body_html", "link_label", "link_url", "order", "is_active")
        widgets = {"body_html": TinyMCETextarea(attrs={"rows": 12})}


@admin.register(LandingSettings)
class LandingSettingsAdmin(PlatformAdminMixin, admin.ModelAdmin):
    list_display = ("hero_title", "primary_cta_label", "secondary_cta_label", "updated_at")
    readonly_fields = ("updated_at",)
    fieldsets = (
        ("Hero", {"fields": ("hero_kicker", "hero_title", "hero_text")}),
        (
            "Rubriken-Sektion",
            {"fields": ("rubrics_kicker", "rubrics_title", "rubrics_intro")},
        ),
        (
            "SEO",
            {
                "fields": (
                    "seo_title",
                    "seo_description",
                    "og_image",
                    "updated_at",
                )
            },
        ),
        (
            "Instagram-Sektion",
            {
                "fields": (
                    "instagram_kicker",
                    "instagram_title",
                    "instagram_intro",
                    "instagram_profile_url",
                )
            },
        ),
        (
            "Buttons",
            {
                "fields": (
                    "primary_cta_label",
                    "primary_cta_url",
                    "secondary_cta_label",
                    "secondary_cta_url",
                )
            },
        ),
    )

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class InstagramConnectionAdminForm(forms.ModelForm):
    access_token = forms.CharField(
        label="Access Token",
        required=False,
        widget=forms.PasswordInput(render_value=False, attrs={"autocomplete": "off"}),
        help_text=(
            "Long-lived Token aus der Meta-App mit Instagram Login. Leer lassen, "
            "um das gespeicherte Token zu behalten."
        ),
    )

    class Meta:
        model = InstagramConnection
        fields = (
            "is_enabled",
            "account_username",
            "instagram_user_id",
            "access_token",
            "token_expires_at",
            "last_attempt_at",
            "last_success_at",
            "last_error",
        )

    def clean_access_token(self):
        value = (self.cleaned_data.get("access_token") or "").strip()
        if value:
            return value
        if self.instance.pk:
            return self.instance.access_token
        return ""


@admin.register(InstagramConnection)
class InstagramConnectionAdmin(PlatformAdminMixin, admin.ModelAdmin):
    form = InstagramConnectionAdminForm
    fieldsets = (
        (
            "Betrieb",
            {
                "fields": (
                    "is_enabled",
                    "account_username",
                    "instagram_user_id",
                    "access_token",
                    "token_expires_at",
                )
            },
        ),
        (
            "Status",
            {
                "fields": (
                    "token_configured",
                    "freshness_status",
                    "last_attempt_at",
                    "last_success_at",
                    "last_error",
                )
            },
        ),
    )
    list_display = (
        "is_enabled",
        "account_username",
        "token_configured",
        "freshness_status",
        "last_success_at",
        "last_error",
    )
    readonly_fields = (
        "token_configured",
        "freshness_status",
        "last_attempt_at",
        "last_success_at",
        "last_error",
    )

    def token_configured(self, obj):
        return "Ja" if obj.access_token else "Nein"

    token_configured.short_description = "Token gespeichert"

    def freshness_status(self, obj):
        if not obj.is_enabled:
            return "Deaktiviert"
        if obj.last_success_at is None:
            return "Noch kein erfolgreicher Sync"
        stale_before = timezone.now() - timedelta(days=settings.INSTAGRAM_CACHE_STALE_DAYS)
        if obj.last_success_at < stale_before:
            return format_html(
                '<strong style="color: #b91c1c;">{}</strong>',
                "Veraltet – Sektion ausgeblendet",
            )
        return "Aktuell"

    freshness_status.short_description = "Datenstand"

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(InstagramPost)
class InstagramPostAdmin(PlatformAdminMixin, admin.ModelAdmin):
    fields = (
        "preview_image",
        "instagram_id",
        "media_type",
        "permalink",
        "posted_at",
        "caption_excerpt",
        "alt_text",
        "is_visible",
        "fetched_at",
    )
    readonly_fields = (
        "preview_image",
        "instagram_id",
        "media_type",
        "permalink",
        "posted_at",
        "caption_excerpt",
        "fetched_at",
    )
    list_display = (
        "preview_image",
        "instagram_id",
        "media_type",
        "posted_at",
        "is_visible",
        "fetched_at",
    )
    list_display_links = ("instagram_id",)
    list_editable = ("is_visible",)
    list_filter = ("media_type", "is_visible")
    search_fields = ("instagram_id", "caption_excerpt")
    ordering = ("-posted_at",)

    def preview_image(self, obj):
        if not obj.image:
            return "–"
        return format_html(
            '<img src="{}" alt="{}" style="max-height: 96px; max-width: 96px; border-radius: 6px;">',
            obj.image.url,
            obj.resolved_alt_text,
        )

    preview_image.short_description = "Vorschau"

    def has_add_permission(self, request):
        return False

    def delete_model(self, request, obj):
        obj.image.delete(save=False)
        super().delete_model(request, obj)

    def delete_queryset(self, request, queryset):
        for obj in queryset:
            obj.image.delete(save=False)
        super().delete_queryset(request, queryset)


@admin.register(LandingSection)
class LandingSectionAdmin(PlatformAdminMixin, admin.ModelAdmin):
    form = LandingSectionAdminForm
    list_display = ("title", "order", "is_active", "updated_at")
    list_editable = ("order", "is_active")
    search_fields = ("title", "body_html")


@admin.register(LandingFaq)
class LandingFaqAdmin(PlatformAdminMixin, admin.ModelAdmin):
    list_display = ("question", "order", "is_active", "updated_at")
    list_editable = ("order", "is_active")
    search_fields = ("question", "answer", "answer_waitlist")


@admin.register(NavigationItem)
class NavigationItemAdmin(PlatformAdminMixin, admin.ModelAdmin):
    list_display = ("label", "location", "url", "order", "is_active")
    list_editable = ("order", "is_active")
    list_filter = ("location", "is_active")
    search_fields = ("label", "url")


@admin.register(RubricCopy)
class RubricCopyAdmin(PlatformAdminMixin, admin.ModelAdmin):
    list_display = ("slug", "title", "claim", "updated_at")
    readonly_fields = ("slug", "updated_at")

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
