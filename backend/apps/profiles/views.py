from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from apps.lounge.forms import CheckInForm
from apps.lounge.models import CheckIn
from apps.lounge.services import check_in_when_label
from apps.preferences.models import PreferenceAnswer
from apps.profiles.forms import (
    MemberProfileForm,
    OnboardingModeForm,
    OnboardingQuotesForm,
    ProfileIdentityForm,
    TraitSelectionForm,
)
from apps.profiles.models import (
    MODE_TOGETHER,
    POLARITY_DISLIKE,
    POLARITY_LIKE,
    MemberProfile,
)
from apps.profiles.services import (
    MIN_DISLIKES,
    MIN_LIKES,
    ONBOARDING_STEP_LABELS,
    ONBOARDING_STEPS,
    can_use_together_mode,
    complete_onboarding,
    custom_trait_text,
    ensure_progress,
    get_or_create_profile,
    get_profile,
    get_progress,
    mark_step_complete,
    maybe_complete_onboarding,
    next_incomplete_step,
    onboarding_check_in_state,
    onboarding_checklist,
    onboarding_missing,
    onboarding_step_status,
    owner_membership_for,
    partner_membership_for,
    profile_released,
    profile_status_version,
    quotes_for,
    save_onboarding_check_in,
    save_quotes,
    send_onboarding_reminder,
    set_onboarding_mode,
    set_traits,
    shared_likes,
    traits_for,
)


def _owner_membership(request):
    try:
        return owner_membership_for(request.user)
    except ValidationError as exc:
        raise PermissionDenied("Kein Zugriff auf das Profil.") from exc


def _completion_state(clubroom, user, profile=None) -> dict:
    checks = onboarding_checklist(clubroom=clubroom, user=user)
    done_count = sum(1 for item in checks if item["done"])
    return {
        "checks": checks,
        "done_count": done_count,
        "total": len(checks),
        "percent": round(done_count / len(checks) * 100) if checks else 0,
        "complete": done_count == len(checks),
    }


def _trait_form_initial(clubroom, user, polarity):
    traits = traits_for(clubroom=clubroom, user=user, polarity=polarity)
    return {
        "catalog_items": [trait.catalog_item_id for trait in traits if trait.catalog_item_id],
        "custom": custom_trait_text(clubroom=clubroom, user=user, polarity=polarity),
    }


def _profile_forms(clubroom, user, profile, overrides=None):
    overrides = overrides or {}
    forms = {
        "identity": overrides.get("identity") or ProfileIdentityForm(instance=user),
        "likes": overrides.get("likes")
        or TraitSelectionForm(
            clubroom=clubroom,
            user=user,
            polarity=POLARITY_LIKE,
            initial=_trait_form_initial(clubroom, user, POLARITY_LIKE),
        ),
        "dislikes": overrides.get("dislikes")
        or TraitSelectionForm(
            clubroom=clubroom,
            user=user,
            polarity=POLARITY_DISLIKE,
            initial=_trait_form_initial(clubroom, user, POLARITY_DISLIKE),
        ),
        "needs": overrides.get("needs") or MemberProfileForm(instance=profile, required_fields=()),
    }
    return forms


def _profile_context(request, membership, overrides=None):
    clubroom = membership.clubroom
    user = request.user
    profile = get_profile(clubroom, user) or MemberProfile(clubroom=clubroom, user=user)
    forms = _profile_forms(clubroom, user, profile, overrides=overrides)
    likes = traits_for(clubroom=clubroom, user=user, polarity=POLARITY_LIKE)
    dislikes = traits_for(clubroom=clubroom, user=user, polarity=POLARITY_DISLIKE)
    progress = get_progress(clubroom, user)
    partner = partner_membership_for(clubroom, user)
    latest_check_in = (
        CheckIn.objects.filter(clubroom=clubroom, user=user)
        .order_by("-date", "-created_at", "-id")
        .first()
    )
    preference_answers = list(
        PreferenceAnswer.objects.filter(clubroom=clubroom, user=user)
        .select_related("question")
        .order_by("-updated_at", "-id")[:3]
    )
    return {
        "clubroom": clubroom,
        "membership": membership,
        "profile": profile,
        "profile_form": forms["identity"],
        "likes_form": forms["likes"],
        "dislikes_form": forms["dislikes"],
        "needs_form": forms["needs"],
        "likes": likes,
        "dislikes": dislikes,
        "partner": partner.user if partner else None,
        "partner_released": bool(
            partner and profile_released(clubroom=clubroom, user=partner.user)
        ),
        "progress": progress,
        "onboarding_complete": progress is not None and progress.completed_at is not None,
        "missing_items": onboarding_missing(clubroom, user, progress),
        "completion": _completion_state(clubroom, user, profile),
        "latest_check_in": latest_check_in,
        "latest_check_in_when": check_in_when_label(latest_check_in),
        "preference_answers": preference_answers,
        "quotes": quotes_for(clubroom=clubroom, user=user),
        "profile_live_version": profile_status_version(clubroom=clubroom, extra="profile"),
        "active_tab": "me",
    }


@login_required
def my_profile(request):
    membership = _owner_membership(request)
    clubroom = membership.clubroom
    maybe_complete_onboarding(clubroom=clubroom, user=request.user)
    if request.method == "POST":
        section = request.POST.get("section", "")
        if section == "identity":
            form = ProfileIdentityForm(request.POST, instance=request.user)
            if form.is_valid():
                form.save()
                maybe_complete_onboarding(clubroom=clubroom, user=request.user)
                messages.success(request, "Über mich gespeichert.")
                return redirect(f"{reverse('profiles:me')}#ueber-mich")
            context = _profile_context(request, membership, overrides={"identity": form})
            return render(request, "profiles/profile.html", context)
        if section in {"likes", "dislikes"}:
            polarity = POLARITY_LIKE if section == "likes" else POLARITY_DISLIKE
            form = TraitSelectionForm(
                request.POST,
                clubroom=clubroom,
                user=request.user,
                polarity=polarity,
            )
            if form.is_valid():
                set_traits(
                    clubroom=clubroom,
                    user=request.user,
                    polarity=polarity,
                    catalog_items=form.cleaned_data["catalog_items"],
                    custom_labels=form.cleaned_data["custom"],
                )
                maybe_complete_onboarding(clubroom=clubroom, user=request.user)
                messages.success(
                    request,
                    "Ich mag gespeichert." if section == "likes" else "Ich mag nicht gespeichert.",
                )
                anchor = "ich-mag" if section == "likes" else "ich-mag-nicht"
                return redirect(f"{reverse('profiles:me')}#{anchor}")
            context = _profile_context(
                request,
                membership,
                overrides={("likes" if section == "likes" else "dislikes"): form},
            )
            return render(request, "profiles/profile.html", context)
        if section == "needs":
            profile = get_or_create_profile(clubroom, request.user)
            form = MemberProfileForm(request.POST, instance=profile, required_fields=())
            if form.is_valid():
                saved = form.save(commit=False)
                saved.clubroom = clubroom
                saved.user = request.user
                saved.save()
                maybe_complete_onboarding(clubroom=clubroom, user=request.user)
                messages.success(request, "Wie ich ticke gespeichert.")
                return redirect(f"{reverse('profiles:me')}#wie-ich-ticke")
            context = _profile_context(request, membership, overrides={"needs": form})
            return render(request, "profiles/profile.html", context)
        messages.error(request, "Unbekannter Bereich.")
        return redirect("profiles:me")
    return render(request, "profiles/profile.html", _profile_context(request, membership))


@login_required
def profile_status_live(request):
    membership = _owner_membership(request)
    maybe_complete_onboarding(clubroom=membership.clubroom, user=request.user)
    context = _profile_context(request, membership)
    from apps.core.live import live_response

    return live_response(
        request,
        template="profiles/_profile_status.html",
        context=context,
        version=context["profile_live_version"],
    )


@login_required
def partner_profile(request):
    membership = _owner_membership(request)
    clubroom = membership.clubroom
    partner = partner_membership_for(clubroom, request.user)
    partner_user = partner.user if partner else None
    is_released = bool(partner_user and profile_released(clubroom=clubroom, user=partner_user))
    latest_check_in = (
        CheckIn.objects.filter(clubroom=clubroom, user=partner_user)
        .order_by("-date", "-created_at", "-id")
        .first()
        if is_released
        else None
    )
    context = {
        "clubroom": clubroom,
        "membership": membership,
        "partner": partner_user,
        "partner_released": is_released,
        "profile": get_profile(clubroom, partner_user) if is_released else None,
        "likes": (
            traits_for(clubroom=clubroom, user=partner_user, polarity=POLARITY_LIKE)
            if is_released
            else []
        ),
        "dislikes": (
            traits_for(clubroom=clubroom, user=partner_user, polarity=POLARITY_DISLIKE)
            if is_released
            else []
        ),
        "quotes": quotes_for(clubroom=clubroom, user=partner_user) if is_released else {},
        "preference_answers": (
            list(
                PreferenceAnswer.objects.filter(clubroom=clubroom, user=partner_user)
                .select_related("question")
                .order_by("-updated_at", "-id")[:3]
            )
            if is_released
            else []
        ),
        "latest_check_in": latest_check_in,
        "latest_check_in_when": check_in_when_label(latest_check_in),
        "partner_progress": get_progress(clubroom, partner_user) if partner_user else None,
        "active_tab": "partner",
    }
    return render(request, "profiles/partner.html", context)


def _onboarding_step_context(request, membership, progress, step, form=None):
    clubroom = membership.clubroom
    user = request.user
    profile = get_profile(clubroom, user) or MemberProfile(clubroom=clubroom, user=user)
    partner = partner_membership_for(clubroom, user)
    can_together = can_use_together_mode(clubroom)
    if form is None:
        if step == "mode":
            form = OnboardingModeForm(initial={"mode": progress.mode}, can_together=can_together)
        elif step == "identity":
            form = ProfileIdentityForm(instance=user)
        elif step == "likes":
            form = TraitSelectionForm(
                clubroom=clubroom,
                user=user,
                polarity=POLARITY_LIKE,
                min_count=MIN_LIKES,
                initial=_trait_form_initial(clubroom, user, POLARITY_LIKE),
            )
        elif step == "dislikes":
            form = TraitSelectionForm(
                clubroom=clubroom,
                user=user,
                polarity=POLARITY_DISLIKE,
                min_count=MIN_DISLIKES,
                initial=_trait_form_initial(clubroom, user, POLARITY_DISLIKE),
            )
        elif step == "needs":
            form = MemberProfileForm(
                instance=profile,
                include_fields=("communication_need", "conflict_need", "closeness_need"),
                required_fields=("communication_need",),
            )
        elif step == "focus":
            form = MemberProfileForm(
                instance=profile,
                include_fields=("current_focus", "daily_rhythm"),
                required_fields=("current_focus",),
            )
        elif step == "quotes":
            form = OnboardingQuotesForm(clubroom=clubroom, user=user)
        elif step == "checkin":
            existing = onboarding_check_in_state(clubroom=clubroom, user=user)
            initial = (
                {
                    "mood": existing.mood,
                    "energy": existing.energy,
                    "closeness": existing.closeness,
                }
                if existing
                else None
            )
            form = CheckInForm(initial=initial)
    step_status = onboarding_step_status(clubroom=clubroom, user=user, progress=progress)
    step_rows = []
    reached_current = False
    for key in ONBOARDING_STEPS:
        if progress.completed_at is not None and key == "checkin":
            continue
        is_done = bool(step_status.get(key))
        is_current = key == step
        if is_current:
            reached_current = True
        step_rows.append(
            {
                "key": key,
                "label": ONBOARDING_STEP_LABELS[key],
                "done": is_done,
                "current": is_current,
                "upcoming": not is_done and not is_current and reached_current,
            }
        )
    partner_progress = get_progress(clubroom, partner.user) if partner else None
    return {
        "clubroom": clubroom,
        "membership": membership,
        "progress": progress,
        "step": step,
        "step_label": ONBOARDING_STEP_LABELS.get(step, ""),
        "step_rows": step_rows,
        "form": form,
        "partner": partner.user if partner else None,
        "partner_progress": partner_progress,
        "partner_completed": bool(
            partner_progress is not None and partner_progress.completed_at is not None
        ),
        "can_together": can_together,
        "existing_check_in": onboarding_check_in_state(clubroom=clubroom, user=user),
        "own_likes": traits_for(clubroom=clubroom, user=user, polarity=POLARITY_LIKE),
        "own_dislikes": traits_for(clubroom=clubroom, user=user, polarity=POLARITY_DISLIKE),
        "shared_likes": shared_likes(clubroom),
        "profile": profile,
        "quotes": quotes_for(clubroom=clubroom, user=user),
        "missing_items": onboarding_missing(clubroom, user, progress),
        "onboarding_fahrplan_version": profile_status_version(
            clubroom=clubroom, extra=f"onboarding:{step}"
        ),
        "active_tab": "onboarding",
    }


def _render_onboarding(request, membership, progress, step, form=None, status=200):
    context = _onboarding_step_context(request, membership, progress, step, form=form)
    return render(request, "profiles/onboarding.html", context, status=status)


def _onboarding_redirect(step):
    return redirect(f"{reverse('profiles:onboarding')}?schritt={step}")


def _next_onboarding_target(progress, clubroom):
    if progress.completed_at is None:
        return next_incomplete_step(progress)
    partner = partner_membership_for(clubroom, progress.user)
    partner_progress = get_progress(clubroom, partner.user) if partner else None
    if (
        progress.mode == MODE_TOGETHER
        and partner_progress is not None
        and partner_progress.completed_at is None
    ):
        return "handoff"
    return "done"


@login_required
def onboarding(request):
    membership = _owner_membership(request)
    clubroom = membership.clubroom
    progress = ensure_progress(clubroom, request.user)
    maybe_complete_onboarding(clubroom=clubroom, user=request.user)
    progress.refresh_from_db()
    partner = partner_membership_for(clubroom, request.user)
    partner_progress = get_progress(clubroom, partner.user) if partner else None

    if request.method == "POST":
        step = request.POST.get("step", "")
        if progress.completed_at is not None and step not in ONBOARDING_STEPS:
            return _onboarding_redirect(_next_onboarding_target(progress, clubroom))
        if step == "mode":
            form = OnboardingModeForm(request.POST, can_together=can_use_together_mode(clubroom))
            if form.is_valid():
                set_onboarding_mode(
                    clubroom=clubroom, user=request.user, mode=form.cleaned_data["mode"]
                )
                maybe_complete_onboarding(clubroom=clubroom, user=request.user)
                progress.refresh_from_db()
                return _onboarding_redirect(_next_onboarding_target(progress, clubroom))
            return _render_onboarding(request, membership, progress, step, form=form, status=200)
        if step == "identity":
            form = ProfileIdentityForm(request.POST, instance=request.user)
            if form.is_valid():
                form.save()
                mark_step_complete(progress, "identity")
                maybe_complete_onboarding(clubroom=clubroom, user=request.user)
                progress.refresh_from_db()
                return _onboarding_redirect(_next_onboarding_target(progress, clubroom))
            return _render_onboarding(request, membership, progress, step, form=form, status=200)
        if step in {"likes", "dislikes"}:
            polarity = POLARITY_LIKE if step == "likes" else POLARITY_DISLIKE
            form = TraitSelectionForm(
                request.POST,
                clubroom=clubroom,
                user=request.user,
                polarity=polarity,
                min_count=MIN_LIKES if step == "likes" else MIN_DISLIKES,
            )
            if form.is_valid():
                set_traits(
                    clubroom=clubroom,
                    user=request.user,
                    polarity=polarity,
                    catalog_items=form.cleaned_data["catalog_items"],
                    custom_labels=form.cleaned_data["custom"],
                )
                mark_step_complete(progress, step)
                maybe_complete_onboarding(clubroom=clubroom, user=request.user)
                progress.refresh_from_db()
                return _onboarding_redirect(_next_onboarding_target(progress, clubroom))
            return _render_onboarding(request, membership, progress, step, form=form, status=200)
        if step in {"needs", "focus"}:
            profile = get_or_create_profile(clubroom, request.user)
            if step == "needs":
                include_fields = (
                    "communication_need",
                    "conflict_need",
                    "closeness_need",
                )
                required_fields = ("communication_need",)
            else:
                include_fields = ("current_focus", "daily_rhythm")
                required_fields = ("current_focus",)
            form = MemberProfileForm(
                request.POST,
                instance=profile,
                include_fields=include_fields,
                required_fields=required_fields,
            )
            if form.is_valid():
                saved = form.save(commit=False)
                saved.clubroom = clubroom
                saved.user = request.user
                saved.save()
                mark_step_complete(progress, step)
                maybe_complete_onboarding(clubroom=clubroom, user=request.user)
                progress.refresh_from_db()
                return _onboarding_redirect(_next_onboarding_target(progress, clubroom))
            return _render_onboarding(request, membership, progress, step, form=form, status=200)
        if step == "quotes":
            form = OnboardingQuotesForm(request.POST, clubroom=clubroom, user=request.user)
            if form.is_valid():
                try:
                    save_quotes(
                        clubroom=clubroom,
                        user=request.user,
                        like_answer=form.cleaned_data["like_answer"],
                        dislike_answer=form.cleaned_data["dislike_answer"],
                    )
                except ValidationError as exc:
                    form.add_error(None, exc)
                    return _render_onboarding(
                        request, membership, progress, step, form=form, status=200
                    )
                mark_step_complete(progress, "quotes")
                maybe_complete_onboarding(clubroom=clubroom, user=request.user)
                progress.refresh_from_db()
                return _onboarding_redirect(_next_onboarding_target(progress, clubroom))
            return _render_onboarding(request, membership, progress, step, form=form, status=200)
        if step == "checkin":
            form = CheckInForm(request.POST)
            if form.is_valid():
                try:
                    save_onboarding_check_in(
                        clubroom=clubroom,
                        user=request.user,
                        mood=form.cleaned_data["mood"],
                        energy=form.cleaned_data["energy"],
                        closeness=form.cleaned_data["closeness"],
                    )
                except ValidationError as exc:
                    form.add_error(None, exc)
                    return _render_onboarding(
                        request, membership, progress, step, form=form, status=200
                    )
                mark_step_complete(progress, "checkin")
                try:
                    complete_onboarding(clubroom=clubroom, user=request.user)
                except ValidationError as exc:
                    steps = [item for item in (progress.completed_steps or []) if item != "checkin"]
                    progress.completed_steps = steps
                    progress.save(update_fields=["completed_steps", "updated_at"])
                    messages.error(request, str(exc))
                    return _onboarding_redirect(next_incomplete_step(progress))
                progress.refresh_from_db()
                return _onboarding_redirect(_next_onboarding_target(progress, clubroom))
            return _render_onboarding(request, membership, progress, step, form=form, status=200)
        messages.error(request, "Unbekannter Schritt.")
        return _onboarding_redirect(_next_onboarding_target(progress, clubroom))

    requested = request.GET.get("schritt", "")
    if progress.completed_at is not None:
        if requested == "handoff":
            partner_progress = get_progress(clubroom, partner.user) if partner else None
            if (
                progress.mode == MODE_TOGETHER
                and partner_progress is not None
                and partner_progress.completed_at is None
            ):
                return _render_onboarding(request, membership, progress, "handoff")
        elif requested in {"done", ""}:
            if (
                progress.mode == MODE_TOGETHER
                and requested == ""
                and partner is not None
                and (partner_progress is None or partner_progress.completed_at is None)
            ):
                return _render_onboarding(request, membership, progress, "handoff")
            return _render_onboarding(request, membership, progress, "done")
        elif requested in ONBOARDING_STEPS:
            return _render_onboarding(request, membership, progress, requested)
        return _onboarding_redirect("done")

    if requested in {"handoff", "done"}:
        return _onboarding_redirect(next_incomplete_step(progress))
    if requested in ONBOARDING_STEPS:
        step = requested
    else:
        step = next_incomplete_step(progress)
    if step == "done":
        return _onboarding_redirect("checkin")
    return _render_onboarding(request, membership, progress, step)


@login_required
def onboarding_fahrplan_live(request):
    membership = _owner_membership(request)
    clubroom = membership.clubroom
    progress = ensure_progress(clubroom, request.user)
    maybe_complete_onboarding(clubroom=clubroom, user=request.user)
    progress.refresh_from_db()
    step = request.GET.get("schritt", "")
    if step not in ONBOARDING_STEPS and step not in {"handoff", "done"}:
        step = _next_onboarding_target(progress, clubroom)
    context = _onboarding_step_context(request, membership, progress, step)
    from apps.core.live import live_response

    return live_response(
        request,
        template="profiles/_onboarding_fahrplan.html",
        context=context,
        version=context["onboarding_fahrplan_version"],
    )


@login_required
@require_POST
def onboarding_remind(request):
    membership = _owner_membership(request)
    try:
        partner = send_onboarding_reminder(clubroom=membership.clubroom, user=request.user)
    except ValidationError as exc:
        for message in exc.messages:
            messages.error(request, message)
    else:
        messages.success(request, f"Erinnerung an {partner.user.display_label} wurde gesendet.")
    next_step = request.POST.get("next", "")
    if next_step in {"handoff", "done"}:
        return _onboarding_redirect(next_step)
    return redirect("profiles:onboarding")
