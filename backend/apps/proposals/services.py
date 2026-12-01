from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Max
from django.utils import timezone

from apps.clubroom.models import Membership
from apps.clubroom.permissions import GUEST, OWNER
from apps.core.audit import AuditEntry
from apps.core.live import fingerprint
from apps.preferences.models import PreferenceQuestion
from apps.proposals.models import (
    DECISION_ACCEPT,
    DECISION_DEFER,
    DECISION_REJECT,
    STATUS_ACCEPTED,
    STATUS_DEFERRED,
    STATUS_PENDING,
    STATUS_REJECTED,
    TARGET_PREFERENCES,
    TARGET_SEPAREE,
    QuestionProposal,
)

TARGET_MODULES = {TARGET_SEPAREE: "roulette", TARGET_PREFERENCES: "preferences"}


def can_propose(membership: Membership, target: str) -> bool:
    module = TARGET_MODULES.get(target)
    return bool(module and membership.role != GUEST and membership.has_module_access(module))


def visible_proposals(*, clubroom, user, target, is_owner: bool):
    base = QuestionProposal.objects.filter(clubroom=clubroom, target=target).exclude(
        status=STATUS_REJECTED
    )
    if not is_owner:
        base = base.filter(proposed_by=user)
    return base.select_related("proposed_by").prefetch_related("decisions__owner")


def pending_proposals(*, clubroom, target):
    return (
        QuestionProposal.objects.filter(
            clubroom=clubroom,
            target=target,
            status__in=[STATUS_PENDING, STATUS_DEFERRED],
        )
        .select_related("proposed_by")
        .prefetch_related("decisions__owner")
    )


def proposals_version(*, proposals, target, membership, is_owner):
    return fingerprint(
        proposals,
        extra=f"{target}:{membership.pk}:{int(is_owner)}",
    )


def _audit(action, *, actor, proposal, **metadata):
    return AuditEntry.objects.create(
        actor=actor,
        action=action,
        target_type="proposals.questionproposal",
        target_id=str(proposal.pk),
        metadata={"target": proposal.target, **metadata},
    )


def _active_owners(clubroom):
    return list(
        clubroom.memberships.filter(revoked_at__isnull=True, role=OWNER).select_related("user")
    )


def _apply_accepted(proposal: QuestionProposal) -> None:
    if proposal.target == TARGET_SEPAREE:
        from apps.roulette.models import DEFAULT_MATCH_RULE, Deck, Question

        deck = Deck.objects.filter(
            clubroom=proposal.clubroom,
            code="EIGENE",
        ).first()
        if deck is None:
            deck = Deck.objects.create(
                clubroom=proposal.clubroom,
                code="EIGENE",
                title="Eigene Fragen",
                description="Vom Clubraum vorgeschlagene und gemeinsam angenommene Fragen.",
                intensity=1,
                requires_opt_in=False,
            )
        order = (deck.questions.aggregate(max_order=Max("order"))["max_order"] or 0) + 1
        Question.objects.create(
            deck=deck,
            order=order,
            text=proposal.text,
            answer_type="choice",
            match_rule=DEFAULT_MATCH_RULE,
        )
    else:
        PreferenceQuestion.objects.get_or_create(
            key=f"custom-{proposal.pk}",
            defaults={
                "clubroom": proposal.clubroom,
                "text": proposal.text,
                "polarity": proposal.polarity,
                "is_active": True,
            },
        )


@transaction.atomic
def decide_proposal(
    *, proposal: QuestionProposal, owner: Membership, decision: str
) -> QuestionProposal:
    if owner.role != OWNER or owner.clubroom_id != proposal.clubroom_id:
        raise ValidationError("Nur Hauptmitglieder dieses Clubraums entscheiden.")
    if proposal.status not in {STATUS_PENDING, STATUS_DEFERRED}:
        raise ValidationError("Dieser Vorschlag ist bereits entschieden.")
    if decision not in {DECISION_ACCEPT, DECISION_REJECT, DECISION_DEFER}:
        raise ValidationError("Unbekannte Entscheidung.")
    proposal.decisions.update_or_create(owner=owner.user, defaults={"decision": decision})
    _audit("proposal.decision", actor=owner.user, proposal=proposal, decision=decision)

    owners = _active_owners(proposal.clubroom)
    owner_ids = {membership.user_id for membership in owners}
    decisions = {item.owner_id: item.decision for item in proposal.decisions.all()}
    if any(decisions.get(owner_id) == DECISION_REJECT for owner_id in owner_ids):
        proposal.status = STATUS_REJECTED
        proposal.decided_at = timezone.now()
    elif owner_ids and all(decisions.get(owner_id) == DECISION_ACCEPT for owner_id in owner_ids):
        proposal.status = STATUS_ACCEPTED
        proposal.accepted_at = timezone.now()
        proposal.decided_at = proposal.accepted_at
        _apply_accepted(proposal)
    elif owner_ids and all(decisions.get(owner_id) == DECISION_DEFER for owner_id in owner_ids):
        proposal.status = STATUS_DEFERRED
        proposal.decided_at = timezone.now()
    else:
        proposal.status = STATUS_PENDING
        proposal.decided_at = None
    proposal.save(update_fields=["status", "decided_at", "accepted_at", "updated_at"])
    return proposal


@transaction.atomic
def reopen_proposal(*, proposal: QuestionProposal, owner: Membership) -> QuestionProposal:
    if owner.role != OWNER or owner.clubroom_id != proposal.clubroom_id:
        raise ValidationError(
            "Nur Hauptmitglieder dieses Clubraums dürfen den Vorschlag wieder öffnen."
        )
    if proposal.status != STATUS_DEFERRED:
        raise ValidationError("Nur zurückgestellte Vorschläge können wieder geöffnet werden.")
    proposal.decisions.all().delete()
    proposal.status = STATUS_PENDING
    proposal.decided_at = None
    proposal.save(update_fields=["status", "decided_at", "updated_at"])
    _audit("proposal.reopen", actor=owner.user, proposal=proposal)
    return proposal
