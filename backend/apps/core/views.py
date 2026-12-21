from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import render
from django.views import View
from django.views.decorators.cache import never_cache
from django.views.generic import TemplateView

from apps.clubroom.services import active_membership_for
from apps.core.search import (
    default_features,
    search_features,
    visible_features,
    with_rubric_copy,
)


class HomeView(TemplateView):
    template_name = "home.html"


class HealthView(View):
    def get(self, request):
        return JsonResponse({"status": "ok", "service": "club-zweisam"})


@login_required
@never_cache
def app_search(request):
    query = (request.GET.get("q") or "").strip()[:80]
    membership = active_membership_for(request.user)
    features = with_rubric_copy(visible_features(request.user, membership))
    if query:
        items = search_features(features, query)
    else:
        items = default_features(features)
    return render(
        request,
        "search/_results.html",
        {
            "query": query,
            "items": items,
            "result_count": len(items),
            "is_default": not bool(query),
        },
    )
