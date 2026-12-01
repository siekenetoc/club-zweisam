import json

from django.conf import settings
from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import Count
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.content_studio.forms import GenerateContentForm, RejectDraftForm, ReviewDraftForm
from apps.content_studio.models import BATCH_FAILED, DRAFT_PENDING, ContentBatch, ContentDraft
from apps.content_studio.registry import CONTENT_TYPES
from apps.content_studio.services.generation import GenerationDisabledError, generate_candidates
from apps.content_studio.services.publishing import (
    approve_draft,
    bulk_approve,
    bulk_reject,
    deactivate_published,
    reject_draft,
)
from apps.core.permissions import is_platform_admin


def _platform_admin_or_denied(request):
    if not is_platform_admin(request.user):
        raise PermissionDenied("Nur Plattform-Admins.")


@staff_member_required
def index(request):
    _platform_admin_or_denied(request)
    content_type = request.GET.get("content_type", "")
    status = request.GET.get("status", DRAFT_PENDING)
    drafts = ContentDraft.objects.select_related("batch", "reviewed_by").order_by(
        "-created_at", "-id"
    )
    if content_type:
        drafts = drafts.filter(content_type=content_type)
    if status:
        drafts = drafts.filter(status=status)
    drafts = list(drafts[:100])
    batches = ContentBatch.objects.select_related("created_by")[:10]
    status_counts = {
        row["status"]: row["total"]
        for row in ContentDraft.objects.values("status").annotate(total=Count("id"))
    }
    return render(
        request,
        "content_studio/index.html",
        {
            "generate_form": GenerateContentForm(),
            "drafts": drafts,
            "batches": batches,
            "content_types": CONTENT_TYPES,
            "selected_type": content_type,
            "selected_status": status,
            "status_counts": status_counts,
            "studio_enabled": getattr(settings, "CONTENT_STUDIO_ENABLED", False),
            "status_choices": (
                (DRAFT_PENDING, "Zur Prüfung"),
                ("published", "Freigegeben"),
                ("rejected", "Abgelehnt"),
                ("duplicate", "Duplikat"),
                ("failed", "Fehlgeschlagen"),
            ),
        },
    )


@staff_member_required
@require_POST
def generate(request):
    _platform_admin_or_denied(request)
    form = GenerateContentForm(request.POST)
    if not form.is_valid():
        for errors in form.errors.values():
            for error in errors:
                messages.error(request, error)
        return redirect("content_studio:index")
    try:
        batch = generate_candidates(
            content_type=form.cleaned_data["content_type"],
            count=form.cleaned_data["count"],
            params=form.params(),
            actor=request.user,
        )
    except GenerationDisabledError as exc:
        messages.error(request, str(exc))
    else:
        if batch.status == BATCH_FAILED:
            messages.error(request, batch.error_summary or "Keine Vorschläge erzeugt.")
        else:
            messages.success(
                request,
                f"{batch.created_count} Vorschläge erzeugt, "
                f"{batch.rejected_count} übersprungen.",
            )
    return redirect("content_studio:index")


@staff_member_required
def draft_detail(request, pk):
    _platform_admin_or_denied(request)
    draft = get_object_or_404(
        ContentDraft.objects.select_related("batch", "reviewed_by"),
        pk=pk,
    )
    if request.method == "POST":
        action = request.POST.get("action")
        if action == "reject":
            reject_form = RejectDraftForm(request.POST)
            if reject_form.is_valid():
                try:
                    reject_draft(
                        draft=draft,
                        actor=request.user,
                        note=reject_form.cleaned_data["review_note"],
                    )
                except ValidationError as exc:
                    messages.error(request, exc.messages[0])
                else:
                    messages.success(request, "Vorschlag abgelehnt.")
                    return redirect("content_studio:index")
        elif action == "deactivate":
            try:
                deactivate_published(draft=draft, actor=request.user)
            except ValidationError as exc:
                messages.error(request, exc.messages[0])
            else:
                messages.success(request, "Inhalt deaktiviert.")
                return redirect("content_studio:index")
        else:
            form = ReviewDraftForm(request.POST)
            if form.is_valid():
                try:
                    approve_draft(
                        draft=draft,
                        actor=request.user,
                        payload=form.payload(),
                        allow_stage3=form.cleaned_data["allow_stage3"],
                    )
                except ValidationError as exc:
                    messages.error(request, exc.messages[0])
                else:
                    messages.success(request, "Inhalt freigegeben.")
                    return redirect("content_studio:index")
        return redirect("content_studio:draft", pk=draft.pk)

    form = ReviewDraftForm(
        initial={
            "payload_json": json.dumps(draft.payload, ensure_ascii=False, indent=2),
            "allow_stage3": bool(draft.payload.get("consent_stage", 0) >= 3),
        }
    )
    return render(
        request,
        "content_studio/draft.html",
        {
            "draft": draft,
            "form": form,
            "reject_form": RejectDraftForm(),
        },
    )


@staff_member_required
@require_POST
def bulk(request):
    _platform_admin_or_denied(request)
    ids = request.POST.getlist("draft_ids")
    drafts = list(ContentDraft.objects.filter(pk__in=ids, status=DRAFT_PENDING))
    action = request.POST.get("action")
    if action == "approve":
        approved, errors = bulk_approve(
            drafts=drafts,
            actor=request.user,
            allow_stage3=request.POST.get("allow_stage3") == "on",
        )
        messages.success(request, f"{approved} Vorschläge freigegeben.")
        for error in errors:
            messages.error(request, error)
    elif action == "reject":
        rejected, errors = bulk_reject(
            drafts=drafts,
            actor=request.user,
            note=request.POST.get("review_note", ""),
        )
        messages.success(request, f"{rejected} Vorschläge abgelehnt.")
        for error in errors:
            messages.error(request, error)
    else:
        messages.error(request, "Unbekannte Aktion.")
    return redirect("content_studio:index")
