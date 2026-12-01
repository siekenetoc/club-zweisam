from django.contrib import admin

from apps.content_studio.models import ContentBatch, ContentDraft, ContentUsage
from apps.core.permissions import is_platform_admin


class PlatformAdminReadOnlyMixin:
    def has_module_permission(self, request):
        return is_platform_admin(request.user)

    def has_view_permission(self, request, obj=None):
        return is_platform_admin(request.user)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(ContentBatch)
class ContentBatchAdmin(PlatformAdminReadOnlyMixin, admin.ModelAdmin):
    list_display = (
        "created_at",
        "content_type",
        "status",
        "requested_count",
        "created_count",
        "rejected_count",
        "provider",
        "model_name",
    )
    list_filter = ("content_type", "status")
    readonly_fields = (
        "content_type",
        "module",
        "status",
        "requested_count",
        "created_count",
        "rejected_count",
        "provider",
        "model_name",
        "prompt_version",
        "params",
        "error_summary",
        "created_by",
        "created_at",
        "updated_at",
    )


@admin.register(ContentDraft)
class ContentDraftAdmin(PlatformAdminReadOnlyMixin, admin.ModelAdmin):
    list_display = (
        "created_at",
        "content_type",
        "status",
        "published_model",
        "reviewed_by",
    )
    list_filter = ("content_type", "status")
    readonly_fields = (
        "batch",
        "content_type",
        "module",
        "payload",
        "normalized_text",
        "dedupe_key",
        "status",
        "review_note",
        "reviewed_by",
        "reviewed_at",
        "published_model",
        "published_object_id",
        "created_at",
        "updated_at",
    )


@admin.register(ContentUsage)
class ContentUsageAdmin(PlatformAdminReadOnlyMixin, admin.ModelAdmin):
    list_display = ("used_at", "clubroom", "content_type", "object_id", "period_key", "context")
    list_filter = ("content_type",)
    readonly_fields = (
        "clubroom",
        "content_type",
        "object_id",
        "used_at",
        "period_key",
        "context",
        "created_at",
        "updated_at",
    )
