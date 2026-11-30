import random
import time

from django.db.models import Q
from django.utils import timezone

from apps.clubroom.models import Membership
from apps.clubroom.permissions import OWNER
from apps.preferences.models import (
    POLARITY_DISLIKE,
    PreferenceAnswer,
    PreferenceQuestion,
)

SPOTLIGHT_PREFIX = "preference_spotlight"
SPOTLIGHT_TTL_SECONDS = 6 * 60 * 60


def active_questions(clubroom=None):
    questions = PreferenceQuestion.objects.filter(is_active=True)
    if clubroom is not None:
        questions = questions.filter(Q(clubroom__isnull=True) | Q(clubroom=clubroom))
    return questions


def question_for_key(key: str | None, clubroom=None):
    if not key:
        return None
    return active_questions(clubroom).filter(key=key).first()


def next_unanswered_question(*, clubroom, user):
    answered = PreferenceAnswer.objects.filter(clubroom=clubroom, user=user).values_list(
        "question_id", flat=True
    )
    questions = list(active_questions(clubroom).exclude(pk__in=answered))
    mode = random.SystemRandom().choice
    return mode(questions) if questions else None


def progress_for(*, clubroom, user):
    total = active_questions(clubroom).count()
    answered = PreferenceAnswer.objects.filter(
        clubroom=clubroom,
        user=user,
        question__is_active=True,
        question__in=active_questions(clubroom),
    ).count()
    return {"answered": answered, "total": total}


def partner_answers(*, clubroom, user):
    partner_ids = list(
        Membership.objects.filter(clubroom=clubroom, revoked_at__isnull=True, role=OWNER)
        .exclude(user=user)
        .values_list("user_id", flat=True)
    )
    return (
        PreferenceAnswer.objects.filter(
            clubroom=clubroom,
            user_id__in=partner_ids,
            question__is_active=True,
        )
        .select_related("user", "question")
        .order_by("question_id")
    )


def _phrase(answer: PreferenceAnswer) -> str:
    label = "nicht mag" if answer.polarity == POLARITY_DISLIKE else "mag"
    return f"Was {answer.user.display_label} {label}: „{answer.answer}“"


def spotlight_answer(*, clubroom, user, session, refresh: bool = False):
    key = f"{SPOTLIGHT_PREFIX}_{clubroom.pk}_{user.pk}"
    answers = partner_answers(clubroom=clubroom, user=user)
    if not answers.exists():
        session.pop(key, None)
        return None

    now = time.time()
    current = session.get(key) if isinstance(session.get(key), dict) else None
    if not refresh and current and now - current.get("selected_at", 0) < SPOTLIGHT_TTL_SECONDS:
        selected = answers.filter(pk=current.get("id")).first()
        if selected is not None:
            return _spotlight_payload(selected)

    candidates = list(answers)
    last_id = current.get("id") if current else None
    if len(candidates) > 1 and last_id:
        alternatives = [answer for answer in candidates if answer.pk != last_id]
        if alternatives:
            candidates = alternatives
    selected = random.SystemRandom().choice(candidates)
    session[key] = {"id": selected.pk, "selected_at": now}
    session.modified = True
    return _spotlight_payload(selected)


def _spotlight_payload(answer: PreferenceAnswer) -> dict:
    return {
        "id": answer.pk,
        "user": answer.user,
        "answer": answer.answer,
        "polarity": answer.polarity,
        "question": answer.question,
        "phrase": _phrase(answer),
        "selected_at": timezone.now(),
    }
