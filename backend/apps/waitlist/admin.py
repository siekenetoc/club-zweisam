import csv

from django.contrib import admin
from django.http import HttpResponse

from apps.waitlist.models import WaitlistEntry
from apps.waitlist.services import CSV_HEADER, csv_rows


@admin.action(description="Ausgewählte Warteliste als CSV exportieren")
def export_selected(modeladmin, request, queryset):
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="warteliste.csv"'
    response.write("\ufeff")
    writer = csv.writer(response, delimiter=";")
    writer.writerow(CSV_HEADER)
    writer.writerows(csv_rows(queryset))
    return response


@admin.register(WaitlistEntry)
class WaitlistEntryAdmin(admin.ModelAdmin):
    list_display = ("email", "name", "status", "created_at", "confirmed_at", "launch_notified_at")
    list_filter = ("status", "source", "created_at")
    search_fields = ("email",)
    readonly_fields = (
        "created_at",
        "updated_at",
        "consent_at",
        "consent_version",
        "consent_text",
        "consent_ip",
        "consent_user_agent",
        "confirmation_token_hash",
        "confirmation_expires_at",
        "last_confirmation_sent_at",
        "platform_notified_at",
        "launch_notified_at",
    )
    actions = (export_selected,)
    ordering = ("-created_at",)
