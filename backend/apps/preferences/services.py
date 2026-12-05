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

SPOTLIGHT_HEADLINES = {
    "like-alltag": "Was {name} an einem ganz normalen Tag besonders mag",
    "dislike-no-go": "Was {name} auf keinen Fall mag",
    "like-kleine-freude": "Womit {name} sich eine kleine Freude macht",
    "dislike-nach-langem-tag": "Was {name} nach einem langen Tag gar nicht mag",
    "like-ritual": "Welches kleine Ritual {name} mag",
    "dislike-ueberraschung": "Was {name} bei Überraschungen nicht mag",
    "like-essen": "Was {name} besonders gern isst",
    "dislike-zeit-zu-zweit": "Was {name} in eurer Zeit zu zweit auf keinen Fall mag",
    "like-zaertlichkeit": "Wie {name} Zärtlichkeit am liebsten mag",
    "dislike-streit": "Was {name} im Streit auf keinen Fall mag",
    "like-wochenende": "Was für {name} zu einem guten Wochenende gehört",
    "dislike-alltag": "Was {name} im Alltag überhaupt nicht mag",
    "like-freier-abend": "Was {name} an einem freien Abend am liebsten macht",
    "dislike-ungeduld": "Was {name} nicht mag, wenn {name} müde ist",
    "like-geruch": "Welcher Geruch für {name} nach Zuhause riecht",
    "dislike-kleine-dinge": "Welche kleine Sache im Alltag {name} gar nicht mag",
    "like-beruehrung": "Welche Berührung {name} besonders gut tut",
    "dislike-druck": "Was {name} nicht mag, wenn es um Erwartungen geht",
    "like-musik": "Welche Musik {name} in Stimmung bringt",
    "dislike-gerauesche": "Welches Geräusch {name} überhaupt nicht mag",
    "like-ort": "An welchem Ort {name} sich besonders wohl fühlt",
    "dislike-verhalten": "Welches Verhalten {name} im Streit nicht mag",
    "like-zeit": "Wie {name} am liebsten Zeit zu zweit verbringt",
    "dislike-planung": "Was {name} nicht mag, wenn sich Pläne ändern",
}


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


def _headline(answer: PreferenceAnswer) -> str:
    template = SPOTLIGHT_HEADLINES.get(answer.question.key)
    if template:
        return template.format(name=answer.user.display_label)
    label = "nicht mag" if answer.polarity == POLARITY_DISLIKE else "mag"
    return f"Was {answer.user.display_label} {label}:"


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
        "headline": _headline(answer),
        "phrase": f"{_headline(answer)}: „{answer.answer}“",
        "selected_at": timezone.now(),
    }
