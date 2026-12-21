from django.contrib import admin

from apps.calendar.models import (
    SurpriseDoor,
    SurpriseEvent,
    SurprisePause,
    SurprisePrompt,
)


@admin.register(SurprisePrompt)
class SurprisePromptAdmin(admin.ModelAdmin):
    list_display = ("family_key", "title", "category", "is_active")
    list_filter = ("category", "is_active")
    search_fields = ("family_key", "title", "text")
    ordering = ("family_key", "id")


@admin.register(SurpriseEvent)
class SurpriseEventAdmin(admin.ModelAdmin):
    list_display = ("title", "clubroom", "kind", "start_date", "end_date", "status", "is_system")
    list_filter = ("kind", "status", "is_system")
    search_fields = ("title", "clubroom__name")
    readonly_fields = [field.name for field in SurpriseEvent._meta.fields]

    def has_add_permission(self, request):
        return False


@admin.register(SurpriseDoor)
class SurpriseDoorAdmin(admin.ModelAdmin):
    list_display = ("event", "day", "title", "opened_at", "skipped_at")
    list_filter = ("category",)
    search_fields = ("title", "event__title")
    exclude = ("content",)
    readonly_fields = [field.name for field in SurpriseDoor._meta.fields if field.name != "content"]

    def has_add_permission(self, request):
        return False


@admin.register(SurprisePause)
class SurprisePauseAdmin(admin.ModelAdmin):
    list_display = ("clubroom", "user", "created_at")
    readonly_fields = [field.name for field in SurprisePause._meta.fields]

    def has_add_permission(self, request):
        return False
