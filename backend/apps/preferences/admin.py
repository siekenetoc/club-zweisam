from django.contrib import admin

from apps.preferences.models import PreferenceQuestion


@admin.register(PreferenceQuestion)
class PreferenceQuestionAdmin(admin.ModelAdmin):
    list_display = ("text", "polarity", "is_active", "updated_at")
    list_filter = ("polarity", "is_active")
    search_fields = ("key", "text")
    prepopulated_fields = {"key": ("text",)}
