from django.contrib import admin

from apps.gratitude.models import GratitudeEntry


@admin.register(GratitudeEntry)
class GratitudeEntryAdmin(admin.ModelAdmin):
    list_display = ("author", "clubroom", "short_text", "created_at")
    list_filter = ("clubroom", "created_at")
    search_fields = ("author__username", "author__email")
    readonly_fields = ("created_at", "updated_at")

    @admin.display(description="Danke")
    def short_text(self, obj):
        return obj.text[:80]
