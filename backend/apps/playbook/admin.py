from django.contrib import admin

from apps.playbook.models import Challenge


@admin.register(Challenge)
class ChallengeAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "category",
        "intensity",
        "consent_stage",
        "duration_min",
        "points",
        "is_active",
    )
    list_filter = ("category", "consent_stage", "is_active")
    search_fields = ("title", "description")
