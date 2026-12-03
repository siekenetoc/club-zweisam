from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect, render

from apps.clubroom.models import Membership
from apps.clubroom.permissions import OWNER
from apps.gratitude.forms import GratitudeEditFormSet, GratitudeEntryFormSet
from apps.gratitude.models import GratitudeEntry
from apps.gratitude.services import DEFAULT_GRATITUDE_TEXTS


def _owner_membership(request) -> Membership:
    membership = (
        Membership.objects.filter(
            user=request.user,
            revoked_at__isnull=True,
            clubroom__deleted_at__isnull=True,
        )
        .select_related("clubroom")
        .first()
    )
    if (
        membership is None
        or membership.role != OWNER
        or not membership.has_module_access("gratitude")
    ):
        raise PermissionDenied("Kein Zugriff auf das Danke-Modul.")
    return membership


@login_required
def index(request):
    membership = _owner_membership(request)
    entries = GratitudeEntry.objects.filter(
        clubroom=membership.clubroom,
        author=request.user,
    )
    has_entries = entries.exists()
    formset_class = GratitudeEditFormSet if has_entries else GratitudeEntryFormSet
    if request.method == "POST":
        formset = formset_class(request.POST, queryset=entries)
        if formset.is_valid():
            for form in formset.forms:
                if form.cleaned_data.get("DELETE"):
                    if form.instance.pk:
                        form.instance.delete()
                    continue
                text = (form.cleaned_data.get("text") or "").strip()
                if not text:
                    continue
                if not form.has_changed() and not form.instance.pk and not form.initial.get("text"):
                    continue
                entry = form.save(commit=False)
                entry.clubroom = membership.clubroom
                entry.author = request.user
                entry.text = text
                entry.save()
            messages.success(request, "Deine Danke-Einträge wurden gespeichert.")
            return redirect("gratitude:index")
    else:
        initial = [{"text": text} for text in DEFAULT_GRATITUDE_TEXTS] if not has_entries else None
        formset = formset_class(queryset=entries, initial=initial)
    return render(
        request,
        "gratitude/index.html",
        {
            "formset": formset,
            "has_entries": has_entries,
        },
    )
