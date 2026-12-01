from django.contrib import admin

from apps.roulette.models import Deck, Question, SecretDeal


@admin.register(Deck)
class DeckAdmin(admin.ModelAdmin):
    list_display = ("code", "title", "intensity", "requires_opt_in")
    list_filter = ("requires_opt_in", "intensity")
    search_fields = ("code", "title")


@admin.register(Question)
class QuestionAdmin(admin.ModelAdmin):
    list_display = ("deck", "order", "short_text", "answer_type", "is_active")
    list_filter = ("deck", "answer_type", "is_active")
    search_fields = ("text",)
    ordering = ("deck__code", "order")

    @admin.display(description="Frage")
    def short_text(self, obj):
        return obj.text[:80]


@admin.register(SecretDeal)
class SecretDealAdmin(admin.ModelAdmin):
    list_display = ("id", "round", "status", "expires_at", "revealed_at")
    list_filter = ("status",)
    readonly_fields = (
        "round",
        "proposed_by",
        "offered_answer",
        "requested_answer",
        "status",
        "responded_by",
        "responded_at",
        "revealed_at",
        "expires_at",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
