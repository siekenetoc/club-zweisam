from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import render

from apps.clubroom.models import Membership
from apps.core.live import fingerprint, live_response
from apps.roulette.models import ANSWER_LABELS, RESULT_FULL, RESULT_PARTIAL, Match
from apps.vitrine.models import SOURCE_MATCH, Commonality


def _membership_or_denied(request) -> Membership:
    membership = (
        Membership.objects.filter(
            user=request.user,
            revoked_at__isnull=True,
            clubroom__deleted_at__isnull=True,
        )
        .select_related("clubroom")
        .first()
    )
    if membership is None or not membership.has_module_access("vitrine"):
        raise PermissionDenied("Kein Zugriff auf die Vitrine.")
    return membership


def _build_context(request, membership):
    commonalities_qs = Commonality.objects.filter(
        clubroom=membership.clubroom, source_type=SOURCE_MATCH
    )
    pending_matches_qs = Match.objects.filter(
        round__clubroom=membership.clubroom,
        released_at__isnull=True,
        result__in=[RESULT_FULL, RESULT_PARTIAL],
    )
    version = fingerprint(
        commonalities_qs,
        pending_matches_qs,
        extra=f"user:{request.user.pk}",
    )
    commonalities = list(commonalities_qs)
    matches = {
        match.pk: match
        for match in Match.objects.filter(
            pk__in=[item.source_id for item in commonalities]
        ).select_related("question", "question__deck", "round", "user_a", "user_b")
    }
    pending_matches = list(
        pending_matches_qs.select_related("round", "round__deck", "question", "user_a", "user_b")
    )
    pending_match_count = len(pending_matches)
    pending_entries = [
        {
            "match": match,
            "question": match.question.text,
            "round": match.round,
            "releases": [
                {"name": match.user_a.display_label, "released": match.released_by_a},
                {"name": match.user_b.display_label, "released": match.released_by_b},
            ],
        }
        for match in pending_matches
    ]
    entries = []
    for commonality in commonalities:
        match = matches.get(commonality.source_id)
        if match is None:
            continue
        entries.append(
            {
                "category": commonality.category,
                "question": match.question.text,
                "deck": match.question.deck.title,
                "result": match.get_result_display(),
                "answers": [
                    {
                        "name": match.user_a.display_label,
                        "label": ANSWER_LABELS.get(commonality.answer_a, "–"),
                    },
                    {
                        "name": match.user_b.display_label,
                        "label": ANSWER_LABELS.get(commonality.answer_b, "–"),
                    },
                ],
                "created_at": commonality.created_at,
            }
        )
    return (
        {
            "clubroom": membership.clubroom,
            "entries": entries,
            "pending_match_count": pending_match_count,
            "pending_entries": pending_entries,
            "live_version": version,
        },
        version,
    )


@login_required
def index(request):
    membership = _membership_or_denied(request)
    context, _version = _build_context(request, membership)
    return render(request, "vitrine/index.html", context)


@login_required
def live(request):
    membership = _membership_or_denied(request)
    context, version = _build_context(request, membership)
    return live_response(
        request,
        template="vitrine/_live.html",
        context=context,
        version=version,
    )
