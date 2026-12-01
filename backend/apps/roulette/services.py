from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.urls import reverse
from django.utils import timezone

from apps.clubroom.models import Clubroom, Membership
from apps.clubroom.permissions import OWNER
from apps.core.audit import AuditEntry
from apps.feed.models import (
    EVENT_BLIND_ANSWER,
    EVENT_BLIND_BOUNDARY,
    EVENT_BLIND_GUESS,
    EVENT_BLIND_REVEALED,
    EVENT_BLIND_ROUND_STARTED,
    EVENT_DEAL_CANCELLED,
    EVENT_DEAL_DECLINED,
    EVENT_DEAL_PROPOSED,
    EVENT_DEAL_REVEALED,
    EVENT_MATCH_RELEASED,
    EVENT_ROUND_ENDED,
    EVENT_ROUND_STARTED,
)
from apps.feed.services import record_event
from apps.roulette.models import (
    ANSWER_LABELS,
    DEAL_CANCELLED,
    DEAL_DECLINED,
    DEAL_EXPIRED,
    DEAL_PROPOSED,
    DEAL_REVEALED,
    MODE_BLIND,
    MODE_CLASSIC,
    RESULT_FULL,
    RESULT_NONE,
    RESULT_PARTIAL,
    ROUND_MODE_CHOICES,
    AnswerGuess,
    BlindModeOptIn,
    BlindReveal,
    Deck,
    DeckOptIn,
    Match,
    Round,
    RoundQuestion,
    SecretAnswer,
    SecretDeal,
)
from apps.vitrine.models import SOURCE_MATCH, Commonality
from apps.vitrine.services import record_match_commonality


def _audit(action, *, actor, target_type, target_id, **metadata):
    return AuditEntry.objects.create(
        actor=actor,
        action=action,
        target_type=target_type,
        target_id=str(target_id),
        metadata=metadata,
    )


def active_round_for(clubroom: Clubroom):
    return (
        Round.objects.filter(clubroom=clubroom, ended_at__isnull=True)
        .select_related("deck", "started_by")
        .first()
    )


def _require_owner(clubroom: Clubroom, user) -> Membership:
    membership = Membership.objects.filter(
        clubroom=clubroom, user=user, revoked_at__isnull=True
    ).first()
    if membership is None or membership.role != OWNER:
        raise ValidationError("Nur Hauptmitglieder spielen Séparée.")
    if not membership.has_module_access("roulette"):
        raise ValidationError("Kein Zugriff auf Séparée.")
    return membership


def _active_owner_ids(clubroom: Clubroom) -> set[int]:
    return set(
        clubroom.memberships.filter(role=OWNER, revoked_at__isnull=True).values_list(
            "user_id", flat=True
        )
    )


def opted_in_user_ids(clubroom: Clubroom, deck: Deck) -> set[int]:
    return set(
        DeckOptIn.objects.filter(clubroom=clubroom, deck=deck).values_list("user_id", flat=True)
    )


def both_owners_opted_in(clubroom: Clubroom, deck: Deck) -> bool:
    owners = _active_owner_ids(clubroom)
    return bool(owners) and owners.issubset(opted_in_user_ids(clubroom, deck))


def opt_in(*, clubroom: Clubroom, deck: Deck, user) -> DeckOptIn:
    membership = _require_owner(clubroom, user)
    if not deck.requires_opt_in:
        raise ValidationError("Für dieses Deck ist kein Opt-in nötig.")
    opt_in_obj, created = DeckOptIn.objects.get_or_create(clubroom=clubroom, deck=deck, user=user)
    if created:
        _audit(
            "roulette.opt_in",
            actor=user,
            target_type="roulette.deck",
            target_id=deck.pk,
            membership_id=membership.pk,
        )
    return opt_in_obj


def _blind_notify(round_obj: Round, user, event_type: str, chat_text: str, notify_ids):
    if not notify_ids:
        return
    record_event(
        clubroom=round_obj.clubroom,
        event_type=event_type,
        actor=user,
        target_type="roulette.round",
        target_id=round_obj.pk,
        metadata={"round_id": round_obj.pk, "mode": "blind"},
        notify_user_ids=list(notify_ids),
        link_path=reverse("roulette:round", kwargs={"pk": round_obj.pk}),
        chat_notice=chat_text,
        chat_link_label="Zur Runde",
    )


def start_round(*, clubroom: Clubroom, deck: Deck, user, mode: str = MODE_CLASSIC) -> Round:
    _require_owner(clubroom, user)
    if mode not in dict(ROUND_MODE_CHOICES):
        raise ValidationError("Unbekannter Rundenmodus.")
    if deck.clubroom_id is not None and deck.clubroom_id != clubroom.pk:
        raise ValidationError("Dieses Deck gehört nicht zu eurem Clubraum.")
    if mode == MODE_BLIND and not both_owners_blind_opted_in(clubroom):
        raise ValidationError("Für den Blind-Modus müssen beide Hauptmitglieder zustimmen.")
    if deck.requires_opt_in and not both_owners_opted_in(clubroom, deck):
        raise ValidationError("Dieses Deck erfordert das Opt-in beider Hauptmitglieder.")
    with transaction.atomic():
        clubroom = Clubroom.objects.select_for_update().get(pk=clubroom.pk)
        if active_round_for(clubroom) is not None:
            raise ValidationError("Es läuft bereits eine Runde.")
        round_obj = Round.objects.create(clubroom=clubroom, deck=deck, started_by=user, mode=mode)
        question_limit = int(getattr(settings, "ROULETTE_QUESTIONS_PER_ROUND", 0) or 0)
        selected_questions = []
        if (
            question_limit > 0
            and deck.clubroom_id is None
            and getattr(settings, "CONTENT_ROTATION_ENABLED", True)
        ):
            from apps.content_studio.services.rotation import pick_for_clubroom

            selected_questions = pick_for_clubroom(
                clubroom,
                "roulette.question",
                limit=question_limit,
                filters={"deck_code": deck.code},
                seed=str(round_obj.pk),
                context="roulette.round",
            )
        if selected_questions:
            RoundQuestion.objects.bulk_create(
                [
                    RoundQuestion(round=round_obj, question=question, order=index)
                    for index, question in enumerate(selected_questions, start=1)
                ]
            )
        _audit(
            "roulette.round.start",
            actor=user,
            target_type="roulette.round",
            target_id=round_obj.pk,
            deck=deck.code,
        )
        record_event(
            clubroom=clubroom,
            event_type=EVENT_ROUND_STARTED,
            actor=user,
            target_type="roulette.round",
            target_id=round_obj.pk,
            metadata={"deck": deck.code},
        )
        if mode == MODE_BLIND:
            _blind_notify(
                round_obj,
                user,
                EVENT_BLIND_ROUND_STARTED,
                "Eine Blind-Runde wurde gestartet. Antworten bleiben verborgen, bis beide geantwortet und getippt haben.",
                _active_owner_ids(clubroom) - {user.id},
            )
        return round_obj


def _compute_result(question, answer_a: str, answer_b: str) -> str:
    pair = sorted([answer_a, answer_b])
    rule = question.rule()
    if any(sorted(candidate) == pair for candidate in rule.get("full", [])):
        return RESULT_FULL
    if any(sorted(candidate) == pair for candidate in rule.get("partial", [])):
        return RESULT_PARTIAL
    return RESULT_NONE


def _resolve_match(round_obj: Round, question, actor):
    answers = list(
        round_obj.answers.filter(question=question).select_related("user").order_by("user_id")
    )
    if len(answers) != 2 or answers[0].user_id == answers[1].user_id:
        return None

    existing = Match.objects.filter(round=round_obj, question=question).first()
    if existing is not None:
        return existing

    answer_a, answer_b = answers
    if answer_a.is_boundary or answer_b.is_boundary:
        result = RESULT_NONE
    else:
        result = _compute_result(question, answer_a.answer, answer_b.answer)

    try:
        with transaction.atomic():
            match = Match.objects.create(
                round=round_obj,
                question=question,
                user_a=answer_a.user,
                user_b=answer_b.user,
                result=result,
                boundary_a=answer_a.is_boundary,
                boundary_b=answer_b.is_boundary,
            )
    except IntegrityError:
        return Match.objects.get(round=round_obj, question=question)

    _audit(
        "roulette.match",
        actor=actor,
        target_type="roulette.match",
        target_id=match.pk,
        result=result,
    )
    return match


def _refresh_match_after_answer(match: Match, question, actor) -> Match:
    answers = list(
        match.round.answers.filter(question=question).select_related("user").order_by("user_id")
    )
    if len(answers) != 2 or answers[0].user_id == answers[1].user_id:
        return match
    result = RESULT_NONE
    if not (answers[0].is_boundary or answers[1].is_boundary):
        result = _compute_result(question, answers[0].answer, answers[1].answer)

    released = match.released_at is not None
    if released:
        Commonality.objects.filter(source_type=SOURCE_MATCH, source_id=match.pk).delete()
        match.released_by_a = False
        match.released_by_b = False
        match.released_at = None
    match.result = result
    match.save(
        update_fields=[
            "result",
            "released_by_a",
            "released_by_b",
            "released_at",
            "updated_at",
        ]
    )
    _audit(
        "roulette.match.update",
        actor=actor,
        target_type="roulette.match",
        target_id=match.pk,
        result=result,
        release_reset=released,
    )
    return match


def submit_answer(
    *, round_obj: Round, question, user, answer: str, is_boundary: bool
) -> SecretAnswer:
    _require_owner(round_obj.clubroom, user)
    if answer not in ANSWER_LABELS:
        raise ValidationError("Unbekannte Antwort.")
    if question.deck_id != round_obj.deck_id:
        raise ValidationError("Diese Frage gehört nicht zum Deck der Runde.")
    if (
        round_obj.question_links.exists()
        and not round_obj.question_links.filter(question=question).exists()
    ):
        raise ValidationError("Diese Frage gehört nicht zu dieser Runde.")

    with transaction.atomic():
        round_obj = Round.objects.select_for_update().get(pk=round_obj.pk)
        if not round_obj.is_active:
            raise ValidationError("Diese Runde ist bereits beendet.")
        answer_obj = SecretAnswer.objects.filter(
            round=round_obj, question=question, user=user
        ).first()
        previous_boundary = bool(answer_obj and answer_obj.is_boundary)
        if answer_obj is not None and answer_is_locked(answer_obj):
            raise ValidationError("Diese Antwort ist gerade für einen Deal reserviert.")
        created = answer_obj is None
        if answer_obj is None:
            answer_obj = SecretAnswer.objects.create(
                round=round_obj,
                question=question,
                user=user,
                answer=answer,
                is_boundary=is_boundary,
            )
        else:
            answer_obj.answer = answer
            answer_obj.is_boundary = is_boundary
            answer_obj.save(update_fields=["answer", "is_boundary", "updated_at"])

        _audit(
            "roulette.answer.create" if created else "roulette.answer.update",
            actor=user,
            target_type="roulette.secretanswer",
            target_id=answer_obj.pk,
            round_id=round_obj.pk,
            question_id=question.pk,
            boundary=is_boundary,
        )
        match = Match.objects.filter(round=round_obj, question=question).first()
        if match is not None:
            _refresh_match_after_answer(match, question, user)
        else:
            _resolve_match(round_obj, question, user)
        if round_obj.mode == MODE_BLIND:
            partner_ids = _active_owner_ids(round_obj.clubroom) - {user.id}
            if is_boundary and not previous_boundary:
                _blind_notify(
                    round_obj,
                    user,
                    EVENT_BLIND_BOUNDARY,
                    "Eine Grenze wurde gesetzt. Diese Frage wird nicht aufgelöst.",
                    partner_ids,
                )
            elif created and not is_boundary:
                _blind_notify(
                    round_obj,
                    user,
                    EVENT_BLIND_ANSWER,
                    "In der Blind-Runde wurde eine Antwort abgegeben.",
                    partner_ids,
                )
            reveal = _resolve_blind(round_obj, question, user)
            if reveal is not None:
                _blind_notify(
                    round_obj,
                    user,
                    EVENT_BLIND_REVEALED,
                    "Die Blind-Runde ist aufgelöst. Öffnet Séparée für das Ergebnis.",
                    _active_owner_ids(round_obj.clubroom),
                )
        return answer_obj


def release_match(*, match: Match, user) -> Match:
    _require_owner(match.round.clubroom, user)
    if match.round.mode == MODE_BLIND:
        raise ValidationError("Im Blind-Modus gibt es keine klassische Freigabe.")
    with transaction.atomic():
        match = (
            Match.objects.select_for_update()
            .select_related("round", "question", "question__deck", "round__clubroom")
            .get(pk=match.pk)
        )
        if match.round.ended_at is not None:
            raise ValidationError("Diese Runde ist bereits beendet.")
        flag = match.release_flag_for(user)
        if flag is None:
            raise ValidationError("Du bist nicht Teil dieses Matches.")
        if flag == "a" and match.released_by_a:
            raise ValidationError("Du hast bereits freigegeben.")
        if flag == "b" and match.released_by_b:
            raise ValidationError("Du hast bereits freigegeben.")

        if flag == "a":
            match.released_by_a = True
        else:
            match.released_by_b = True

        if match.released_by_a and match.released_by_b:
            match.released_at = timezone.now()
            if match.result in {RESULT_FULL, RESULT_PARTIAL}:
                record_match_commonality(match=match)

        match.save(
            update_fields=[
                "released_by_a",
                "released_by_b",
                "released_at",
                "updated_at",
            ]
        )
        _audit(
            "roulette.release",
            actor=user,
            target_type="roulette.match",
            target_id=match.pk,
            released=bool(match.released_at),
        )
        if match.released_at is not None:
            record_event(
                clubroom=match.round.clubroom,
                event_type=EVENT_MATCH_RELEASED,
                actor=user,
                target_type="roulette.match",
                target_id=match.pk,
                metadata={"result": match.result},
            )
        return match


def end_round(*, round_obj: Round, user) -> Round:
    _require_owner(round_obj.clubroom, user)
    with transaction.atomic():
        round_obj = Round.objects.select_for_update().get(pk=round_obj.pk)
        if round_obj.ended_at is not None:
            return round_obj
        round_obj.ended_at = timezone.now()
        round_obj.save(update_fields=["ended_at", "updated_at"])
        SecretDeal.objects.filter(round=round_obj, status=DEAL_PROPOSED).update(
            status=DEAL_CANCELLED, responded_at=timezone.now()
        )
        round_obj.guesses.all().delete()
        round_obj.blind_reveals.all().delete()
        round_obj.answers.filter(deleted_at__isnull=True).update(
            answer="", deleted_at=timezone.now(), updated_at=timezone.now()
        )
        _audit(
            "roulette.round.end",
            actor=user,
            target_type="roulette.round",
            target_id=round_obj.pk,
        )
        record_event(
            clubroom=round_obj.clubroom,
            event_type=EVENT_ROUND_ENDED,
            actor=user,
            target_type="roulette.round",
            target_id=round_obj.pk,
        )
        return round_obj


def purge_expired_answers() -> dict[str, int]:
    days = getattr(settings, "ROULETTE_ANSWER_RETENTION_DAYS", 30)
    cutoff = timezone.now() - timedelta(days=days)
    cleared = SecretAnswer.objects.filter(created_at__lt=cutoff, deleted_at__isnull=True).update(
        answer="", deleted_at=timezone.now(), updated_at=timezone.now()
    )
    stale_matches = Match.objects.filter(result=RESULT_NONE, created_at__lt=cutoff)
    deleted_matches = stale_matches.count()
    stale_matches.delete()
    SecretDeal.objects.filter(
        status__in=[DEAL_PROPOSED, DEAL_REVEALED],
    ).filter(
        Q(offered_answer__deleted_at__isnull=False) | Q(requested_answer__deleted_at__isnull=False)
    ).update(status=DEAL_CANCELLED, responded_at=timezone.now())
    stale_guesses = AnswerGuess.objects.filter(created_at__lt=cutoff).delete()[0]
    stale_reveals = BlindReveal.objects.filter(created_at__lt=cutoff).delete()[0]
    expired_deals = SecretDeal.objects.filter(
        status=DEAL_PROPOSED, expires_at__lte=timezone.now()
    ).update(status=DEAL_EXPIRED, responded_at=timezone.now())
    if cleared or deleted_matches or stale_guesses or stale_reveals or expired_deals:
        _audit(
            "roulette.purge",
            actor=None,
            target_type="roulette.maintenance",
            target_id="purge",
            cleared_answers=cleared,
            deleted_non_matches=deleted_matches,
            cleared_guesses=stale_guesses,
            cleared_reveals=stale_reveals,
            expired_deals=expired_deals,
        )
    return {
        "cleared_answers": cleared,
        "deleted_non_matches": deleted_matches,
        "cleared_guesses": stale_guesses,
        "cleared_reveals": stale_reveals,
        "expired_deals": expired_deals,
    }


def deal_candidates(round_obj: Round, user):
    resolve_expired_deals(round_obj)
    if not round_obj.is_active or round_obj.mode == MODE_BLIND:
        return {"own": [], "requested": [], "open_deal": None}
    open_deal = SecretDeal.objects.filter(round=round_obj, status=DEAL_PROPOSED).first()
    if open_deal is not None:
        return {"own": [], "requested": [], "open_deal": open_deal}
    used = set(
        SecretDeal.objects.filter(
            round=round_obj, status__in=[DEAL_PROPOSED, DEAL_REVEALED]
        ).values_list("offered_answer_id", "requested_answer_id")
    )
    used_ids = {answer_id for pair in used for answer_id in pair}
    matches = {
        match.question_id: match
        for match in Match.objects.filter(round=round_obj, released_at__isnull=True).select_related(
            "question"
        )
    }
    own = []
    requested = []
    for answer in SecretAnswer.objects.filter(
        round=round_obj, deleted_at__isnull=True, is_boundary=False
    ).select_related("question", "user"):
        match = matches.get(answer.question_id)
        if match is None or match.has_boundary or answer.pk in used_ids:
            continue
        item = {
            "id": answer.pk,
            "question_id": answer.question_id,
            "question": answer.question.text,
        }
        if answer.user_id == user.id:
            own.append(item)
        else:
            requested.append(item)
    return {"own": own, "requested": requested, "open_deal": open_deal}


def answer_is_locked(answer: SecretAnswer) -> bool:
    if BlindReveal.objects.filter(
        round_id=answer.round_id, question_id=answer.question_id
    ).exists():
        return True
    return (
        SecretDeal.objects.filter(status__in=[DEAL_PROPOSED, DEAL_REVEALED])
        .filter(Q(offered_answer=answer) | Q(requested_answer=answer))
        .exists()
    )


def _deal_participant(deal, user):
    if deal.proposed_by_id == user.id:
        return True
    return deal.requested_answer.user_id == user.id


def propose_deal(*, round_obj: Round, user, offered_answer_id, requested_answer_id):
    _require_owner(round_obj.clubroom, user)
    if round_obj.mode == MODE_BLIND:
        raise ValidationError("Im Blind-Modus gibt es keine Deals.")
    if not round_obj.is_active:
        raise ValidationError("Diese Runde ist bereits beendet.")
    resolve_expired_deals(round_obj)
    if SecretDeal.objects.filter(round=round_obj, status=DEAL_PROPOSED).exists():
        raise ValidationError("Es gibt bereits einen offenen Deal in dieser Runde.")
    offered = SecretAnswer.objects.filter(
        pk=offered_answer_id, round=round_obj, user=user, deleted_at__isnull=True
    ).first()
    requested = (
        SecretAnswer.objects.filter(
            pk=requested_answer_id, round=round_obj, deleted_at__isnull=True
        )
        .exclude(user=user)
        .first()
    )
    if offered is None or requested is None:
        raise ValidationError("Für diese Frage ist gerade kein Deal möglich.")
    if offered.question_id == requested.question_id:
        raise ValidationError("Für diesen Deal braucht es zwei unterschiedliche Fragen.")
    if offered.is_boundary or requested.is_boundary:
        raise ValidationError("Grenzen sind nicht verhandelbar.")
    offered_match = Match.objects.filter(
        round=round_obj, question=offered.question, released_at__isnull=True
    ).first()
    requested_match = Match.objects.filter(
        round=round_obj, question=requested.question, released_at__isnull=True
    ).first()
    if (
        offered_match is None
        or requested_match is None
        or offered_match.has_boundary
        or requested_match.has_boundary
    ):
        raise ValidationError("Für diese Frage ist gerade kein Deal möglich.")
    if answer_is_locked(offered) or answer_is_locked(requested):
        raise ValidationError("Eine der Antworten ist bereits in einem Deal gebunden.")
    deal = SecretDeal.objects.create(
        round=round_obj,
        proposed_by=user,
        offered_answer=offered,
        requested_answer=requested,
        expires_at=timezone.now() + timedelta(hours=48),
    )
    _audit(
        "roulette.deal.propose",
        actor=user,
        target_type="roulette.secretdeal",
        target_id=deal.pk,
        round_id=round_obj.pk,
    )
    record_event(
        clubroom=round_obj.clubroom,
        event_type=EVENT_DEAL_PROPOSED,
        actor=user,
        target_type="roulette.secretdeal",
        target_id=deal.pk,
        metadata={"deal_id": deal.pk, "round_id": round_obj.pk, "status": deal.status},
        notify_user_ids=[requested.user_id],
        link_path=reverse("roulette:round", kwargs={"pk": round_obj.pk}) + "#deal-region",
        chat_notice="Ein Séparée-Deal wurde angeboten.",
        chat_link_label="Zum Deal",
    )
    return deal


def resolve_expired_deals(round_obj: Round) -> int:
    updated = SecretDeal.objects.filter(
        round=round_obj, status=DEAL_PROPOSED, expires_at__lte=timezone.now()
    ).update(status=DEAL_EXPIRED, responded_at=timezone.now())
    if updated:
        _audit(
            "roulette.deal.expire",
            actor=None,
            target_type="roulette.round",
            target_id=round_obj.pk,
            count=updated,
        )
    return updated


def respond_deal(*, deal: SecretDeal, user, action: str):
    _require_owner(deal.round.clubroom, user)
    if not _deal_participant(deal, user) or deal.proposed_by_id == user.id:
        raise ValidationError("Diese Anfrage ist nicht für dich bestimmt.")
    if deal.status != DEAL_PROPOSED:
        raise ValidationError("Dieser Deal ist nicht mehr offen.")
    if deal.expires_at <= timezone.now():
        deal.status = DEAL_EXPIRED
        deal.responded_at = timezone.now()
        deal.save(update_fields=["status", "responded_at", "updated_at"])
        raise ValidationError("Dieser Deal ist abgelaufen.")
    if action == "accept":
        deal.status = DEAL_REVEALED
        deal.revealed_at = timezone.now()
        event = EVENT_DEAL_REVEALED
    elif action == "decline":
        deal.status = DEAL_DECLINED
        event = EVENT_DEAL_DECLINED
    else:
        raise ValidationError("Unbekannte Deal-Antwort.")
    deal.responded_by = user
    deal.responded_at = timezone.now()
    deal.save(update_fields=["status", "responded_by", "responded_at", "revealed_at", "updated_at"])
    _audit(
        f"roulette.deal.{action}",
        actor=user,
        target_type="roulette.secretdeal",
        target_id=deal.pk,
        round_id=deal.round_id,
        status=deal.status,
    )
    record_event(
        clubroom=deal.round.clubroom,
        event_type=event,
        actor=user,
        target_type="roulette.secretdeal",
        target_id=deal.pk,
        metadata={"deal_id": deal.pk, "round_id": deal.round_id, "status": deal.status},
        notify_user_ids=[deal.proposed_by_id],
        link_path=reverse("roulette:round", kwargs={"pk": deal.round_id}) + "#deal-region",
        chat_notice="Ein Séparée-Deal wurde beantwortet.",
        chat_link_label="Zum Deal",
    )
    return deal


def cancel_deal(*, deal: SecretDeal, user):
    _require_owner(deal.round.clubroom, user)
    if deal.proposed_by_id != user.id or deal.status != DEAL_PROPOSED:
        raise ValidationError("Dieser Deal kann nicht abgesagt werden.")
    deal.status = DEAL_CANCELLED
    deal.responded_by = user
    deal.responded_at = timezone.now()
    deal.save(update_fields=["status", "responded_by", "responded_at", "updated_at"])
    record_event(
        clubroom=deal.round.clubroom,
        event_type=EVENT_DEAL_CANCELLED,
        actor=user,
        target_type="roulette.secretdeal",
        target_id=deal.pk,
        metadata={"deal_id": deal.pk, "round_id": deal.round_id, "status": deal.status},
        notify_user_ids=[deal.requested_answer.user_id],
        link_path=reverse("roulette:round", kwargs={"pk": deal.round_id}) + "#deal-region",
        chat_notice="Ein Séparée-Deal wurde abgesagt.",
        chat_link_label="Zur Runde",
    )
    return deal


def deal_reveal_for(deal: SecretDeal, user):
    if deal.status != DEAL_REVEALED or not _deal_participant(deal, user):
        return None
    if deal.proposed_by_id == user.id:
        answer = deal.requested_answer
        other = "partner"
    else:
        answer = deal.offered_answer
        other = "proposer"
    if answer.deleted_at is not None or not answer.answer:
        return None
    return {
        "question": answer.question.text,
        "answer": ANSWER_LABELS.get(answer.answer, answer.answer),
        "other": other,
    }


def blind_opted_in_user_ids(clubroom: Clubroom) -> set[int]:
    return set(BlindModeOptIn.objects.filter(clubroom=clubroom).values_list("user_id", flat=True))


def both_owners_blind_opted_in(clubroom: Clubroom) -> bool:
    owners = _active_owner_ids(clubroom)
    return bool(owners) and owners.issubset(blind_opted_in_user_ids(clubroom))


def toggle_blind_opt_in(*, clubroom: Clubroom, user, enabled: bool):
    _require_owner(clubroom, user)
    active = active_round_for(clubroom)
    if enabled:
        BlindModeOptIn.objects.get_or_create(clubroom=clubroom, user=user)
    else:
        BlindModeOptIn.objects.filter(clubroom=clubroom, user=user).delete()
        if active is not None and active.mode == MODE_BLIND:
            end_round(round_obj=active, user=user)
    return both_owners_blind_opted_in(clubroom)


def _resolve_blind(round_obj: Round, question, actor):
    if round_obj.mode != MODE_BLIND or not round_obj.is_active:
        return None
    if BlindReveal.objects.filter(round=round_obj, question=question).exists():
        return BlindReveal.objects.get(round=round_obj, question=question)
    answers = list(round_obj.answers.filter(question=question).select_related("user"))
    guesses = list(round_obj.guesses.filter(question=question))
    if len(answers) != 2 or len(guesses) != 2:
        return None
    if any(answer.is_boundary for answer in answers):
        return None
    answer_a, answer_b = sorted(answers, key=lambda item: item.user_id)
    result = _compute_result(question, answer_a.answer, answer_b.answer)
    reveal = BlindReveal.objects.create(round=round_obj, question=question, result=result)
    _audit(
        "roulette.blind.reveal",
        actor=actor,
        target_type="roulette.blindreveal",
        target_id=reveal.pk,
        round_id=round_obj.pk,
        question_id=question.pk,
        result=result,
    )
    return reveal


def submit_guess(*, round_obj: Round, question, user, guess: str):
    _require_owner(round_obj.clubroom, user)
    if round_obj.mode != MODE_BLIND:
        raise ValidationError("Tipps gibt es nur im Blind-Modus.")
    if (
        round_obj.question_links.exists()
        and not round_obj.question_links.filter(question=question).exists()
    ):
        raise ValidationError("Diese Frage gehört nicht zu dieser Runde.")
    if guess not in ANSWER_LABELS:
        raise ValidationError("Unbekannter Tipp.")
    own = SecretAnswer.objects.filter(
        round=round_obj, question=question, user=user, deleted_at__isnull=True
    ).first()
    if own is None:
        raise ValidationError("Beantworte die Frage zuerst.")
    if own.is_boundary:
        raise ValidationError("Zu einer Grenze gibt es keinen Tipp.")
    if BlindReveal.objects.filter(round=round_obj, question=question).exists():
        raise ValidationError("Diese Frage ist bereits aufgelöst.")
    guess_obj, created = AnswerGuess.objects.update_or_create(
        round=round_obj,
        question=question,
        guesser=user,
        defaults={"guess": guess},
    )
    partner_ids = _active_owner_ids(round_obj.clubroom) - {user.id}
    if created:
        _blind_notify(
            round_obj,
            user,
            EVENT_BLIND_GUESS,
            "In der Blind-Runde wurde ein Tipp abgegeben.",
            partner_ids,
        )
    reveal = _resolve_blind(round_obj, question, user)
    if reveal is not None:
        _blind_notify(
            round_obj,
            user,
            EVENT_BLIND_REVEALED,
            "Die Blind-Runde ist aufgelöst. Öffnet Séparée für das Ergebnis.",
            _active_owner_ids(round_obj.clubroom),
        )
    return guess_obj
