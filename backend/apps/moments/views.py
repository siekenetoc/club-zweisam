from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.clubroom.models import Membership
from apps.clubroom.permissions import OWNER
from apps.gallery.models import GalleryImage
from apps.insights.models import Insight
from apps.lounge.services import has_weekly_review
from apps.moments.forms import DailyAnswerForm
from apps.moments.models import DailyAnswer, DailyChoice, question_for, sync_prompt_for
from apps.moments.museum import weekly_museum


def _owner(request):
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
        or not membership.has_module_access("moments")
    ):
        raise PermissionDenied("Kein Zugriff auf Momente.")
    return membership


def index(request):
    membership = _owner(request)
    clubroom = membership.clubroom
    day = timezone.localdate()
    question = question_for(day, clubroom)
    answers = list(DailyAnswer.objects.filter(clubroom=clubroom, date=day).select_related("user"))
    own = next((answer for answer in answers if answer.user_id == request.user.id), None)
    partner = next((answer for answer in answers if answer.user_id != request.user.id), None)
    reveal = own is not None and partner is not None
    memories = GalleryImage.objects.filter(
        album__clubroom=clubroom,
        created_at__month=day.month,
        created_at__day=day.day,
        created_at__year__lt=day.year,
    ).select_related("album")[:6]
    insights = Insight.objects.filter(
        clubroom=clubroom,
        status="shared",
        created_at__month=day.month,
        created_at__day=day.day,
        created_at__year__lt=day.year,
    )[:4]
    sync_prompt = sync_prompt_for(day, clubroom)
    choices = list(DailyChoice.objects.filter(clubroom=clubroom, date=day).select_related("user"))
    own_choice = next((choice for choice in choices if choice.user_id == request.user.id), None)
    partner_choice = next((choice for choice in choices if choice.user_id != request.user.id), None)
    sync_reveal = own_choice is not None and partner_choice is not None

    def choice_label(choice):
        if choice is None or sync_prompt is None:
            return ""
        return sync_prompt.option_a if choice.choice == "a" else sync_prompt.option_b

    own_choice_label = choice_label(own_choice)
    partner_choice_label = choice_label(partner_choice)
    return render(
        request,
        "moments/index.html",
        {
            "clubroom": clubroom,
            "day": day,
            "question": question,
            "own_answer": own,
            "partner_answer": partner if reveal else None,
            "reveal": reveal,
            "form": DailyAnswerForm(),
            "memories": memories,
            "insights": insights,
            "sync_prompt": sync_prompt,
            "own_choice": own_choice,
            "partner_choice": partner_choice,
            "sync_reveal": sync_reveal,
            "own_choice_label": own_choice_label,
            "partner_choice_label": partner_choice_label,
        },
    )


@login_required
@require_POST
def answer(request):
    membership = _owner(request)
    form = DailyAnswerForm(request.POST)
    if form.is_valid():
        DailyAnswer.objects.update_or_create(
            clubroom=membership.clubroom,
            user=request.user,
            date=timezone.localdate(),
            defaults={"answer": form.cleaned_data["answer"]},
        )
        messages.success(
            request, "Antwort gespeichert. Sie bleibt verborgen, bis beide geantwortet haben."
        )
    return redirect("moments:index")


@login_required
@require_POST
def sync(request):
    membership = _owner(request)
    choice = request.POST.get("choice", "")
    if choice not in {"a", "b"}:
        messages.error(request, "Bitte wähle eine Option.")
        return redirect(f"{reverse('moments:index')}#gleichklang")
    prompt = sync_prompt_for(timezone.localdate())
    if prompt is None:
        messages.error(request, "Gerade gibt es keine Gleichklang-Frage.")
        return redirect(f"{reverse('moments:index')}#gleichklang")
    DailyChoice.objects.update_or_create(
        clubroom=membership.clubroom,
        user=request.user,
        date=timezone.localdate(),
        defaults={"prompt": prompt, "choice": choice},
    )
    messages.success(request, "Wahl gespeichert. Das Reveal kommt, sobald beide gewählt haben.")
    return redirect(f"{reverse('moments:index')}#gleichklang")


@login_required
def review(request):
    membership = _owner(request)
    opt_in = has_weekly_review(membership.clubroom, request.user)
    return render(
        request,
        "moments/review.html",
        {
            "clubroom": membership.clubroom,
            "opt_in": opt_in,
            "museum": weekly_museum(membership.clubroom, request.user) if opt_in else None,
        },
    )
