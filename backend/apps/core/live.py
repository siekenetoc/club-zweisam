import hashlib

from django.db.models import Count, Max
from django.http import HttpResponse
from django.shortcuts import render
from django.utils.cache import add_never_cache_headers


def is_htmx(request) -> bool:
    return request.headers.get("HX-Request") == "true"


def fingerprint(*querysets, extra: str = "") -> str:
    """Short stable token for a viewer-scoped queryset set.

    Uses row count plus the newest timestamp (or id for models without
    timestamps). Pass exactly the querysets that the region renders for the
    requesting user, so private changes do not re-render the partner.
    """
    parts = []
    for queryset in querysets:
        field_names = {field.name for field in queryset.model._meta.fields}
        aggregate_fields = {"n": Count("pk")}
        stamp_field = None
        if "updated_at" in field_names:
            stamp_field = "updated_at"
        elif "created_at" in field_names:
            stamp_field = "created_at"
        elif "id" in field_names:
            stamp_field = "id"
        if stamp_field is not None:
            aggregate_fields["m"] = Max(stamp_field)
        aggregate = queryset.aggregate(**aggregate_fields)
        newest = aggregate.get("m")
        if newest is None:
            stamp = 0
        elif hasattr(newest, "timestamp"):
            stamp = newest.timestamp()
        else:
            stamp = int(newest)
        parts.append(f"{aggregate['n']}:{stamp}")
    parts.append(extra)
    return hashlib.sha1("|".join(parts).encode("utf-8")).hexdigest()[:16]


def live_response(request, *, template, context, version, status: int = 200):
    """Return 204 when the client token is current, else the rendered partial."""
    if request.GET.get("v") == version:
        response = HttpResponse(status=204)
    else:
        response = render(
            request,
            template,
            {**context, "live_version": version},
            status=status,
        )
    add_never_cache_headers(response)
    response["Vary"] = "Cookie"
    return response


def render_htmx_response(
    request,
    *,
    template,
    context,
    redirect_to: str,
    success_message: str | None = None,
):
    """Render an HTMX partial with OOB flash, otherwise fall back to redirect."""
    if is_htmx(request):
        return render(request, template, context)

    if success_message:
        from django.contrib import messages

        messages.success(request, success_message)
    from django.shortcuts import redirect

    return redirect(redirect_to)
