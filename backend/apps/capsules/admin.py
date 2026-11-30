from django.contrib import admin

from apps.capsules.models import TimeCapsule


@admin.register(TimeCapsule)
class TimeCapsuleAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "clubroom",
        "author",
        "recipient",
        "kind",
        "unlock_at",
        "opened_at",
        "revoked_at",
    )
    list_filter = ("kind", "opened_at", "revoked_at")
    readonly_fields = (
        "clubroom",
        "author",
        "recipient",
        "kind",
        "unlock_at",
        "opened_at",
        "revoked_at",
        "created_at",
        "updated_at",
    )
    exclude = ("content", "reason")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
