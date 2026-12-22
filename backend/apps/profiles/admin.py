from django.contrib import admin

from apps.profiles.models import TraitCatalogItem


@admin.register(TraitCatalogItem)
class TraitCatalogItemAdmin(admin.ModelAdmin):
    list_display = ("label", "polarity", "category", "order", "is_active")
    list_filter = ("polarity", "category", "is_active")
    search_fields = ("key", "label")
    ordering = ("polarity", "category", "order", "label")
