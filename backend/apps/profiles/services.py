from django.core.exceptions import ValidationError
from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from apps.clubroom.models import Membership
from apps.clubroom.permissions import OWNER
from apps.clubroom.services import active_membership_for
from apps.core.audit import AuditEntry
from apps.core.live import fingerprint
from apps.lounge.models import CHECKIN_SOURCE_ONBOARDING, CheckIn, today
from apps.lounge.services import create_check_in
from apps.preferences.models import (
    POLARITY_DISLIKE as PREFERENCE_DISLIKE,
)
from apps.preferences.models import (
    POLARITY_LIKE as PREFERENCE_LIKE,
)
from apps.preferences.models import (
    PreferenceAnswer,
    PreferenceQuestion,
)
from apps.profiles.models import (
    MODE_SOLO,
    MODE_TOGETHER,
    POLARITY_CHOICES,
    POLARITY_DISLIKE,
    POLARITY_LIKE,
    MemberProfile,
    OnboardingProgress,
    ProfileTrait,
)

ONBOARDING_STEPS = (
    "mode",
    "identity",
    "likes",
    "dislikes",
    "needs",
    "focus",
    "quotes",
    "checkin",
)
ONBOARDING_STEP_LABELS = {
    "mode": "Modus",
    "identity": "Über mich",
    "likes": "Ich mag",
    "dislikes": "Ich mag nicht",
    "needs": "Wie ich ticke",
    "focus": "Gerade jetzt",
    "quotes": "Für die Lounge",
    "checkin": "Start-Check-in",
    "handoff": "Gerät weitergeben",
    "done": "Abschluss",
}
MIN_LIKES = 3
MIN_DISLIKES = 2
MAX_CUSTOM_TRAITS = 12
MAX_CUSTOM_LABEL_LENGTH = 80
QUOTE_QUESTIONS = (
    ("like_answer", "like-alltag", PREFERENCE_LIKE),
    ("dislike_answer", "dislike-no-go", PREFERENCE_DISLIKE),
)


def owner_membership_for(user) -> Membership:
    membership = active_membership_for(user)
    if membership is None or membership.role != OWNER:
        raise ValidationError("Kein Zugriff auf das Profil.")
    return membership


def active_owner_memberships(clubroom):
    return (
        Membership.objects.filter(clubroom=clubroom, revoked_at__isnull=True, role=OWNER)
        .select_related("user")
        .order_by("user_id")
    )


def partner_membership_for(clubroom, user):
    return active_owner_memberships(clubroom).exclude(user_id=user.pk).first()


def can_use_together_mode(clubroom) -> bool:
    return active_owner_memberships(clubroom).count() >= 2


def get_or_create_profile(clubroom, user) -> MemberProfile:
    profile, _ = MemberProfile.objects.get_or_create(clubroom=clubroom, user=user)
    return profile


def get_profile(clubroom, user):
    return MemberProfile.objects.filter(clubroom=clubroom, user=user).first()


def get_progress(clubroom, user):
    return OnboardingProgress.objects.filter(clubroom=clubroom, user=user).first()


def ensure_progress(clubroom, user) -> OnboardingProgress:
    progress, _ = OnboardingProgress.objects.get_or_create(
        clubroom=clubroom,
        user=user,
        defaults={"started_at": timezone.now()},
    )
    return progress


def mark_step_complete(progress: OnboardingProgress, step: str) -> None:
    steps = list(progress.completed_steps or [])
    if step not in steps:
        steps.append(step)
    progress.completed_steps = steps
    if progress.started_at is None:
        progress.started_at = timezone.now()
    progress.save(update_fields=["completed_steps", "started_at", "updated_at"])


def onboarding_check_in_done(*, clubroom, user, progress: OnboardingProgress | None = None) -> bool:
    if progress is not None and progress.completed_at is not None:
        return True
    return CheckIn.objects.filter(clubroom=clubroom, user=user).exists()


def onboarding_step_status(
    *, clubroom, user, progress: OnboardingProgress | None = None
) -> dict[str, bool]:
    progress = progress or get_progress(clubroom, user)
    profile = get_profile(clubroom, user)
    quotes = quotes_for(clubroom=clubroom, user=user)
    quote_done = all(
        item["question"] is not None
        and item["answer"] is not None
        and bool((item["answer"].answer or "").strip())
        for item in quotes.values()
    )
    mode_done = bool(
        progress is not None
        and (progress.completed_at is not None or "mode" in (progress.completed_steps or []))
    )
    return {
        "mode": mode_done,
        "identity": bool((user.display_name or "").strip() and (user.bio or "").strip()),
        "likes": trait_count(clubroom=clubroom, user=user, polarity=POLARITY_LIKE) >= MIN_LIKES,
        "dislikes": trait_count(clubroom=clubroom, user=user, polarity=POLARITY_DISLIKE)
        >= MIN_DISLIKES,
        "needs": bool(profile and (profile.communication_need or "").strip()),
        "focus": bool(profile and (profile.current_focus or "").strip()),
        "quotes": quote_done,
        "checkin": onboarding_check_in_done(clubroom=clubroom, user=user, progress=progress),
    }


ONBOARDING_CHECK_ITEMS = (
    ("identity", "Über mich"),
    ("likes", "Ich mag"),
    ("dislikes", "Ich mag nicht"),
    ("needs", "Wie ich ticke"),
    ("focus", "Gerade jetzt"),
    ("quotes", "Für die Lounge"),
    ("checkin", "Start-Check-in"),
)


def onboarding_checklist(
    *, clubroom, user, progress: OnboardingProgress | None = None
) -> list[dict]:
    progress = progress if progress is not None else get_progress(clubroom, user)
    status = onboarding_step_status(clubroom=clubroom, user=user, progress=progress)
    items = ONBOARDING_CHECK_ITEMS
    if progress is not None and progress.completed_at is not None:
        items = tuple(item for item in items if item[0] != "checkin")
    return [{"key": key, "label": label, "done": bool(status.get(key))} for key, label in items]


def next_incomplete_step(progress: OnboardingProgress) -> str:
    if progress.completed_at is not None:
        return "done"
    status = onboarding_step_status(
        clubroom=progress.clubroom, user=progress.user, progress=progress
    )
    for step in ONBOARDING_STEPS:
        if not status.get(step, False):
            return step
    return "done"


def set_onboarding_mode(*, clubroom, user, mode: str) -> OnboardingProgress:
    if mode not in (MODE_SOLO, MODE_TOGETHER):
        raise ValidationError("Unbekannter Onboarding-Modus.")
    if mode == MODE_TOGETHER and not can_use_together_mode(clubroom):
        raise ValidationError(
            "Gemeinsam am Gerät ist erst möglich, wenn dein Gegenüber im Clubraum ist."
        )
    with transaction.atomic():
        progress = ensure_progress(clubroom, user)
        progress.mode = mode
        if progress.started_at is None:
            progress.started_at = timezone.now()
        progress.save(update_fields=["mode", "started_at", "updated_at"])
        mark_step_complete(progress, "mode")
        if mode == MODE_TOGETHER:
            for partner in active_owner_memberships(clubroom).exclude(user_id=user.pk):
                partner_progress = ensure_progress(clubroom, partner.user)
                if partner_progress.completed_at is None:
                    partner_progress.mode = MODE_TOGETHER
                    steps = list(partner_progress.completed_steps or [])
                    if "mode" not in steps:
                        steps.append("mode")
                    partner_progress.completed_steps = steps
                    partner_progress.save(update_fields=["mode", "completed_steps", "updated_at"])
    return progress


def _normalize_custom_labels(labels) -> list[str]:
    if isinstance(labels, str):
        raw_labels = labels.splitlines()
    else:
        raw_labels = labels or []
    cleaned = []
    seen = set()
    for raw in raw_labels:
        label = " ".join(str(raw).strip().split())
        if not label:
            continue
        if len(label) < 2:
            raise ValidationError("Eigene Einträge brauchen mindestens zwei Zeichen.")
        if len(label) > MAX_CUSTOM_LABEL_LENGTH:
            raise ValidationError(
                f"Eigene Einträge dürfen höchstens {MAX_CUSTOM_LABEL_LENGTH} Zeichen lang sein."
            )
        key = label.casefold()
        if key in seen:
            continue
        seen.add(key)
        cleaned.append(label)
    if len(cleaned) > MAX_CUSTOM_TRAITS:
        raise ValidationError(f"Bitte höchstens {MAX_CUSTOM_TRAITS} eigene Einträge pro Bereich.")
    return cleaned


def set_traits(
    *,
    clubroom,
    user,
    polarity: str,
    catalog_items,
    custom_labels,
) -> list[ProfileTrait]:
    valid_polarities = {value for value, _ in POLARITY_CHOICES}
    if polarity not in valid_polarities:
        raise ValidationError("Unbekannter Bereich.")
    catalog_items = list(catalog_items)
    for item in catalog_items:
        if item.polarity != polarity:
            raise ValidationError("Ein Merkmal passt nicht zum gewählten Bereich.")
    custom = _normalize_custom_labels(custom_labels)
    with transaction.atomic():
        ProfileTrait.objects.filter(clubroom=clubroom, user=user, polarity=polarity).delete()
        created = []
        seen_ids = set()
        for item in catalog_items:
            if item.pk in seen_ids:
                continue
            seen_ids.add(item.pk)
            created.append(
                ProfileTrait.objects.create(
                    clubroom=clubroom,
                    user=user,
                    polarity=polarity,
                    catalog_item=item,
                    custom_label="",
                )
            )
        for label in custom:
            created.append(
                ProfileTrait.objects.create(
                    clubroom=clubroom,
                    user=user,
                    polarity=polarity,
                    catalog_item=None,
                    custom_label=label,
                )
            )
        return created


def traits_for(*, clubroom, user, polarity=None):
    queryset = ProfileTrait.objects.filter(clubroom=clubroom, user=user).select_related(
        "catalog_item"
    )
    if polarity is not None:
        queryset = queryset.filter(polarity=polarity)
    return list(queryset.order_by("polarity", "id"))


def trait_count(*, clubroom, user, polarity) -> int:
    return ProfileTrait.objects.filter(clubroom=clubroom, user=user, polarity=polarity).count()


def custom_trait_text(*, clubroom, user, polarity) -> str:
    labels = [
        trait.custom_label
        for trait in ProfileTrait.objects.filter(
            clubroom=clubroom,
            user=user,
            polarity=polarity,
            catalog_item__isnull=True,
        ).order_by("id")
    ]
    return "\n".join(labels)


def preference_question_for(key: str):
    return PreferenceQuestion.objects.filter(key=key, is_active=True).first()


def save_quotes(*, clubroom, user, like_answer: str, dislike_answer: str) -> None:
    values = {
        "like_answer": like_answer,
        "dislike_answer": dislike_answer,
    }
    for field_name, key, polarity in QUOTE_QUESTIONS:
        question = preference_question_for(key)
        if question is None:
            raise ValidationError("Die Lounge-Fragen sind nicht verfügbar.")
        answer = (values.get(field_name) or "").strip()
        if len(answer) < 2:
            raise ValidationError("Bitte beide Sätze kurz ausfüllen.")
        PreferenceAnswer.objects.update_or_create(
            clubroom=clubroom,
            user=user,
            question=question,
            defaults={"polarity": polarity, "answer": answer},
        )


def quotes_for(*, clubroom, user):
    result = {}
    for field_name, key, _polarity in QUOTE_QUESTIONS:
        question = preference_question_for(key)
        answer = None
        if question is not None:
            answer = PreferenceAnswer.objects.filter(
                clubroom=clubroom, user=user, question=question
            ).first()
        result[field_name] = {
            "question": question,
            "answer": answer,
        }
    return result


def onboarding_missing(clubroom, user, progress=None) -> list[str]:
    progress = progress or get_progress(clubroom, user)
    if progress is not None and progress.completed_at is not None:
        return []
    profile = get_profile(clubroom, user)
    missing = []
    if not (user.display_name or "").strip():
        missing.append("Anzeigename")
    if not (user.bio or "").strip():
        missing.append("ein paar Sätze unter „Über mich“")
    if trait_count(clubroom=clubroom, user=user, polarity=POLARITY_LIKE) < MIN_LIKES:
        missing.append(f"mindestens {MIN_LIKES} Einträge bei „Ich mag“")
    if trait_count(clubroom=clubroom, user=user, polarity=POLARITY_DISLIKE) < MIN_DISLIKES:
        missing.append(f"mindestens {MIN_DISLIKES} Einträge bei „Ich mag nicht“")
    if profile is None or not (profile.communication_need or "").strip():
        missing.append("ein Kommunikationsbedürfnis")
    if profile is None or not (profile.current_focus or "").strip():
        missing.append("ein aktueller Fokus")
    for _field_name, key, _polarity in QUOTE_QUESTIONS:
        question = preference_question_for(key)
        if question is None:
            continue
        answer = PreferenceAnswer.objects.filter(
            clubroom=clubroom, user=user, question=question
        ).first()
        if answer is None or not (answer.answer or "").strip():
            missing.append("zwei Sätze für die Lounge")
            break
    if not CheckIn.objects.filter(clubroom=clubroom, user=user).exists():
        missing.append("Start-Check-in")
    return missing


def check_in_today_state(*, clubroom, user):
    return CheckIn.objects.filter(clubroom=clubroom, user=user, date=today()).first()


def onboarding_check_in_state(*, clubroom, user):
    return (
        CheckIn.objects.filter(clubroom=clubroom, user=user)
        .order_by("date", "created_at", "id")
        .first()
    )


def save_onboarding_check_in(*, clubroom, user, mood: int, energy: int, closeness: int):
    existing = onboarding_check_in_state(clubroom=clubroom, user=user)
    if existing is not None:
        return existing
    return create_check_in(
        clubroom=clubroom,
        user=user,
        mood=mood,
        energy=energy,
        closeness=closeness,
        source=CHECKIN_SOURCE_ONBOARDING,
    )


@transaction.atomic
def complete_onboarding(*, clubroom, user) -> OnboardingProgress:
    progress = ensure_progress(clubroom, user)
    if progress.completed_at is not None:
        return progress
    missing = onboarding_missing(clubroom, user, progress=progress)
    if missing:
        raise ValidationError("Für den Abschluss fehlt noch: " + ", ".join(missing) + ".")
    profile = get_or_create_profile(clubroom, user)
    now = timezone.now()
    profile.profile_released_at = now
    profile.save(update_fields=["profile_released_at", "updated_at"])
    progress.completed_at = now
    if progress.started_at is None:
        progress.started_at = now
    progress.save(update_fields=["completed_at", "started_at", "updated_at"])
    AuditEntry.objects.create(
        actor=user,
        action="profile.onboarding.complete",
        target_type="profiles.memberprofile",
        target_id=str(profile.pk),
    )
    from apps.feed.models import EVENT_PROFILE_COMPLETED
    from apps.feed.services import notify_members, record_event

    record_event(
        clubroom=clubroom,
        event_type=EVENT_PROFILE_COMPLETED,
        actor=user,
        target_type="profiles.memberprofile",
        target_id=profile.pk,
        notify=False,
    )
    partner = partner_membership_for(clubroom, user)
    if partner is not None:
        notify_members(
            clubroom=clubroom,
            event_type=EVENT_PROFILE_COMPLETED,
            exclude_user=user,
            user_ids=[partner.user_id],
            link_path="/profil/partner/",
        )
    return progress


def maybe_complete_onboarding(*, clubroom, user):
    progress = get_progress(clubroom, user)
    if progress is not None and progress.completed_at is not None:
        return progress
    if onboarding_missing(clubroom, user, progress):
        return None
    try:
        return complete_onboarding(clubroom=clubroom, user=user)
    except ValidationError:
        return None


def profile_status_version(*, clubroom, extra: str = "") -> str:
    extra_parts = [extra, str(today())]
    for owner_membership in active_owner_memberships(clubroom):
        owner = owner_membership.user
        extra_parts.append(f"{owner.pk}:{owner.display_name}:{owner.pronouns}:{owner.bio}")
    return fingerprint(
        MemberProfile.objects.filter(clubroom=clubroom),
        ProfileTrait.objects.filter(clubroom=clubroom),
        OnboardingProgress.objects.filter(clubroom=clubroom),
        CheckIn.objects.filter(clubroom=clubroom, date=today()),
        PreferenceAnswer.objects.filter(clubroom=clubroom),
        extra="|".join(extra_parts),
    )


def onboarding_overview_context(*, clubroom, viewer) -> dict:
    context = {
        "onboarding_needed": False,
        "onboarding_any_open": False,
        "onboarding_own_checks": [],
        "onboarding_own_done": 0,
        "onboarding_own_total": 0,
        "onboarding_own_next_url": "",
        "onboarding_own_next_label": "",
        "onboarding_partner_checks": [],
        "onboarding_partner_done": 0,
        "onboarding_partner_total": 0,
        "onboarding_partner_user": None,
    }
    owner_memberships = list(active_owner_memberships(clubroom))
    if not any(membership.user_id == viewer.pk for membership in owner_memberships):
        return context
    for owner_membership in owner_memberships:
        maybe_complete_onboarding(clubroom=clubroom, user=owner_membership.user)
    profile_progress = get_progress(clubroom, viewer)
    own_checks = onboarding_checklist(clubroom=clubroom, user=viewer, progress=profile_progress)
    own_done = sum(1 for item in own_checks if item["done"])
    own_total = len(own_checks)
    own_incomplete = (
        profile_progress is None or profile_progress.completed_at is None or own_done < own_total
    )
    own_next_url = ""
    own_next_label = ""
    first_open = next((item for item in own_checks if not item["done"]), None)
    if own_incomplete:
        if first_open is not None:
            own_next_url = f"{reverse('profiles:onboarding')}?schritt={first_open['key']}"
            own_next_label = f"Weiter: {first_open['label']}"
        else:
            own_next_url = reverse("profiles:onboarding")
            own_next_label = "Startpunkt öffnen"
    partner = next(
        (
            owner_membership
            for owner_membership in owner_memberships
            if owner_membership.user_id != viewer.pk
        ),
        None,
    )
    partner_incomplete = False
    partner_checks = []
    partner_done = 0
    partner_total = 0
    partner_user = None
    if partner is not None:
        partner_user = partner.user
        partner_progress = get_progress(clubroom, partner.user)
        partner_checks = onboarding_checklist(
            clubroom=clubroom, user=partner.user, progress=partner_progress
        )
        partner_done = sum(1 for item in partner_checks if item["done"])
        partner_total = len(partner_checks)
        partner_incomplete = (
            partner_progress is None
            or partner_progress.completed_at is None
            or partner_done < partner_total
        )
    context.update(
        {
            "onboarding_needed": own_incomplete,
            "onboarding_any_open": own_incomplete or partner_incomplete,
            "onboarding_own_checks": own_checks,
            "onboarding_own_done": own_done,
            "onboarding_own_total": own_total,
            "onboarding_own_next_url": own_next_url,
            "onboarding_own_next_label": own_next_label,
            "onboarding_partner_checks": partner_checks,
            "onboarding_partner_done": partner_done,
            "onboarding_partner_total": partner_total,
            "onboarding_partner_user": partner_user,
        }
    )
    return context


def send_onboarding_reminder(*, clubroom, user) -> Membership:
    progress = ensure_progress(clubroom, user)
    partner = partner_membership_for(clubroom, user)
    if partner is None:
        raise ValidationError("Es ist noch kein Gegenüber im Clubraum.")
    partner_progress = get_progress(clubroom, partner.user)
    if partner_progress is not None and partner_progress.completed_at is not None:
        raise ValidationError("Dein Gegenüber hat den Startpunkt bereits abgeschlossen.")
    now = timezone.now()
    if progress.last_reminder_at and (now - progress.last_reminder_at).total_seconds() < 3600:
        raise ValidationError("Erinnerung wurde gerade erst gesendet.")
    from apps.feed.models import EVENT_PROFILE_REMINDER
    from apps.feed.services import notify_members

    notify_members(
        clubroom=clubroom,
        event_type=EVENT_PROFILE_REMINDER,
        exclude_user=user,
        user_ids=[partner.user_id],
        link_path="/willkommen/",
    )
    progress.last_reminder_at = now
    progress.save(update_fields=["last_reminder_at", "updated_at"])
    return partner


def profile_released(*, clubroom, user) -> bool:
    profile = get_profile(clubroom, user)
    if not (profile and profile.profile_released_at):
        return False
    progress = get_progress(clubroom, user)
    if progress is not None and progress.mode == MODE_TOGETHER:
        partner = partner_membership_for(clubroom, user)
        if partner is not None:
            partner_progress = get_progress(clubroom, partner.user)
            if partner_progress is None or partner_progress.completed_at is None:
                return False
    return True


def shared_likes(clubroom) -> list[dict]:
    owners = list(active_owner_memberships(clubroom))
    if len(owners) < 2:
        return []
    if not all(profile_released(clubroom=clubroom, user=owner.user) for owner in owners):
        return []
    catalog_by_user = {}
    custom_by_user = {}
    catalog_lookup = {}
    for owner in owners:
        traits = traits_for(clubroom=clubroom, user=owner.user, polarity=POLARITY_LIKE)
        catalog_ids = set()
        custom_labels = {}
        for trait in traits:
            if trait.catalog_item_id:
                catalog_ids.add(trait.catalog_item_id)
                catalog_lookup[trait.catalog_item_id] = trait.catalog_item.label
            elif trait.custom_label:
                custom_labels[trait.custom_label.casefold()] = trait.custom_label
        catalog_by_user[owner.user_id] = catalog_ids
        custom_by_user[owner.user_id] = custom_labels
    common_catalog = set.intersection(*catalog_by_user.values())
    common_custom_keys = set.intersection(*(set(labels) for labels in custom_by_user.values()))
    first_user_id = owners[0].user_id
    labels = [catalog_lookup[item_id] for item_id in common_catalog]
    labels.extend(custom_by_user[first_user_id][key] for key in common_custom_keys)
    return [{"label": label} for label in sorted(labels, key=str.casefold)]


def partner_profile_context(*, clubroom, partner):
    if partner is None or not profile_released(clubroom=clubroom, user=partner):
        return None
    return {
        "user": partner,
        "profile": get_profile(clubroom, partner),
        "likes": traits_for(clubroom=clubroom, user=partner, polarity=POLARITY_LIKE),
        "dislikes": traits_for(clubroom=clubroom, user=partner, polarity=POLARITY_DISLIKE),
        "quotes": quotes_for(clubroom=clubroom, user=partner),
    }
