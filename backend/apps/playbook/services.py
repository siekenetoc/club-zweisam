from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.clubroom.models import Clubroom, Membership
from apps.clubroom.permissions import OWNER
from apps.core.audit import AuditEntry
from apps.feed.models import (
    EVENT_CHALLENGE_ABORTED,
    EVENT_CHALLENGE_COMPLETED,
    EVENT_CHALLENGE_STARTED,
    EVENT_MISSION_ACCEPTED,
    EVENT_MISSION_COMPLETED,
    EVENT_MISSION_DECLINED,
    EVENT_MISSION_PROPOSED,
)
from apps.feed.services import record_event
from apps.playbook.models import Challenge, ChallengeRun, PlaybookOptIn
from apps.points.models import REASON_CHALLENGE
from apps.points.services import award_points


def _audit(action, *, actor, target_type, target_id, **metadata):
    return AuditEntry.objects.create(
        actor=actor,
        action=action,
        target_type=target_type,
        target_id=str(target_id),
        metadata=metadata,
    )


def _require_owner(clubroom, user) -> Membership:
    membership = Membership.objects.filter(
        clubroom=clubroom, user=user, revoked_at__isnull=True
    ).first()
    if membership is None or membership.role != OWNER:
        raise ValidationError("Nur Hauptmitglieder starten Challenges.")
    if not membership.has_module_access("playbook"):
        raise ValidationError("Kein Zugriff auf das Playbook.")
    return membership


def active_owner_ids(clubroom: Clubroom) -> list[int]:
    return list(
        clubroom.memberships.filter(role=OWNER, revoked_at__isnull=True)
        .order_by("user_id")
        .values_list("user_id", flat=True)
    )


def stage3_opted_in_user_ids(clubroom: Clubroom) -> set[int]:
    return set(PlaybookOptIn.objects.filter(clubroom=clubroom).values_list("user_id", flat=True))


def both_owners_opted_in_stage3(clubroom: Clubroom) -> bool:
    owners = set(active_owner_ids(clubroom))
    return bool(owners) and owners.issubset(stage3_opted_in_user_ids(clubroom))


def opt_in_stage3(*, clubroom: Clubroom, user) -> PlaybookOptIn:
    _require_owner(clubroom, user)
    opt_in_obj, created = PlaybookOptIn.objects.get_or_create(clubroom=clubroom, user=user)
    if created:
        _audit(
            "playbook.opt_in",
            actor=user,
            target_type="playbook.optin",
            target_id=opt_in_obj.pk,
        )
    return opt_in_obj


def revoke_opt_in_stage3(*, clubroom: Clubroom, user) -> None:
    _require_owner(clubroom, user)
    PlaybookOptIn.objects.filter(clubroom=clubroom, user=user).delete()
    _audit(
        "playbook.opt_out",
        actor=user,
        target_type="playbook.optin",
        target_id=user.pk,
    )


def active_run_for(clubroom: Clubroom):
    return (
        ChallengeRun.objects.filter(
            clubroom=clubroom, completed_at__isnull=True, aborted_at__isnull=True
        )
        .select_related("challenge", "started_by", "user_a", "user_b")
        .first()
    )


def daily_run_count(clubroom: Clubroom) -> int:
    return ChallengeRun.objects.filter(
        clubroom=clubroom, started_at__date=timezone.localdate()
    ).count()


def start_challenge(*, clubroom: Clubroom, challenge: Challenge, user) -> ChallengeRun:
    _require_owner(clubroom, user)
    if not challenge.is_active:
        raise ValidationError("Diese Challenge ist nicht mehr aktiv.")
    if challenge.requires_opt_in and not both_owners_opted_in_stage3(clubroom):
        raise ValidationError("Stufe 3 erfordert das Opt-in beider Hauptmitglieder.")
    daily_limit = getattr(settings, "PLAYBOOK_DAILY_LIMIT", 3)
    with transaction.atomic():
        clubroom = Clubroom.objects.select_for_update().get(pk=clubroom.pk)
        if active_run_for(clubroom) is not None:
            raise ValidationError("Es läuft bereits eine Challenge.")
        if daily_run_count(clubroom) >= daily_limit:
            raise ValidationError(
                f"Tages-Deckel erreicht ({daily_limit} Challenges pro Tag). "
                "Morgen geht es weiter."
            )
        owner_ids = active_owner_ids(clubroom)
        user_a_id = owner_ids[0]
        user_b_id = owner_ids[1] if len(owner_ids) > 1 else None
        run = ChallengeRun.objects.create(
            challenge=challenge,
            clubroom=clubroom,
            started_by=user,
            user_a_id=user_a_id,
            user_b_id=user_b_id,
        )
        from apps.content_studio.services.rotation import record_usage

        record_usage(
            clubroom=clubroom,
            content_type="playbook.challenge",
            objects=[challenge],
            context="playbook.start",
        )
        _audit(
            "playbook.run.start",
            actor=user,
            target_type="playbook.challengerun",
            target_id=run.pk,
            challenge_id=challenge.pk,
            stage=challenge.consent_stage,
        )
        record_event(
            clubroom=clubroom,
            event_type=EVENT_CHALLENGE_STARTED,
            actor=user,
            target_type="playbook.challengerun",
            target_id=run.pk,
            metadata={"stage": challenge.consent_stage},
        )
        return run


def confirm_run(*, run: ChallengeRun, user) -> ChallengeRun:
    _require_owner(run.clubroom, user)
    with transaction.atomic():
        run = ChallengeRun.objects.select_for_update().get(pk=run.pk)
        if not run.is_active:
            raise ValidationError("Diese Challenge ist bereits beendet.")
        if user.id not in {run.user_a_id, run.user_b_id}:
            raise ValidationError("Du bist nicht Teil dieser Challenge.")
        if run.has_confirmed(user):
            raise ValidationError("Du hast bereits bestätigt.")
        if user.id == run.user_a_id:
            run.confirmed_by_a = True
        else:
            run.confirmed_by_b = True

        participants = run.participants()
        confirmed_all = all(run.confirmation_for(participant) for participant in participants)
        if confirmed_all:
            run.completed_at = timezone.now()
        run.save(
            update_fields=[
                "confirmed_by_a",
                "confirmed_by_b",
                "completed_at",
                "updated_at",
            ]
        )
        _audit(
            "playbook.run.confirm",
            actor=user,
            target_type="playbook.challengerun",
            target_id=run.pk,
            completed=run.is_completed,
        )
        if run.is_completed:
            record_event(
                clubroom=run.clubroom,
                event_type=EVENT_CHALLENGE_COMPLETED,
                actor=user,
                target_type="playbook.challengerun",
                target_id=run.pk,
            )
            for participant in run.participants():
                award_points(
                    clubroom=run.clubroom,
                    user=participant,
                    amount=run.challenge.points,
                    reason=REASON_CHALLENGE,
                    actor=user,
                    confirmed_by_other=True,
                    challenge=True,
                )
        return run


def abort_run(*, run: ChallengeRun, user) -> ChallengeRun:
    _require_owner(run.clubroom, user)
    with transaction.atomic():
        run = ChallengeRun.objects.select_for_update().get(pk=run.pk)
        if not run.is_active:
            raise ValidationError("Diese Challenge ist bereits beendet.")
        if user.id not in {run.user_a_id, run.user_b_id}:
            raise ValidationError("Du bist nicht Teil dieser Challenge.")
        run.aborted_at = timezone.now()
        run.aborted_by = user
        run.save(update_fields=["aborted_at", "aborted_by", "updated_at"])
        _audit(
            "playbook.run.abort",
            actor=user,
            target_type="playbook.challengerun",
            target_id=run.pk,
        )
        record_event(
            clubroom=run.clubroom,
            event_type=EVENT_CHALLENGE_ABORTED,
            actor=user,
            target_type="playbook.challengerun",
            target_id=run.pk,
        )
        return run


def pending_plans(*, clubroom: Clubroom, user):
    from apps.playbook.models import ChallengePlan

    return (
        ChallengePlan.objects.filter(
            clubroom=clubroom,
            status__in=["pending", "accepted"],
        )
        .select_related("challenge", "proposed_by", "accepted_by")
        .order_by("scheduled_for")
    )


def propose_plan(*, clubroom: Clubroom, challenge: Challenge, user, scheduled_for):
    _require_owner(clubroom, user)
    if challenge.requires_opt_in and not both_owners_opted_in_stage3(clubroom):
        raise ValidationError("Stufe 3 erfordert das Opt-in beider Hauptmitglieder.")
    from apps.playbook.models import ChallengePlan

    plan = ChallengePlan.objects.create(
        clubroom=clubroom,
        challenge=challenge,
        proposed_by=user,
        scheduled_for=scheduled_for,
    )
    _audit(
        "playbook.plan.propose",
        actor=user,
        target_type="playbook.challengeplan",
        target_id=plan.pk,
        challenge_id=challenge.pk,
    )
    return plan


def respond_plan(*, plan, user, accept: bool):
    _require_owner(plan.clubroom, user)
    if plan.proposed_by_id == user.id:
        raise ValidationError("Du kannst deinen eigenen Terminvorschlag nicht beantworten.")
    if plan.status != "pending":
        raise ValidationError("Dieser Terminvorschlag ist nicht mehr offen.")
    from apps.calendar.models import KIND_EVENT, CalendarEntry
    from apps.playbook.models import ChallengePlan

    with transaction.atomic():
        plan = ChallengePlan.objects.select_for_update().get(pk=plan.pk)
        if not accept:
            plan.status = "declined"
            plan.declined_at = timezone.now()
            plan.save(update_fields=["status", "declined_at", "updated_at"])
            _audit(
                "playbook.plan.decline",
                actor=user,
                target_type="playbook.challengeplan",
                target_id=plan.pk,
            )
            return plan
        end_at = plan.scheduled_for + timedelta(minutes=plan.challenge.duration_min)
        entry = CalendarEntry.objects.create(
            clubroom=plan.clubroom,
            created_by=user,
            kind=KIND_EVENT,
            title=f"Idee: {plan.challenge.title}"[:160],
            description=plan.challenge.description,
            start_at=plan.scheduled_for,
            end_at=end_at,
        )
        plan.status = "accepted"
        plan.accepted_by = user
        plan.accepted_at = timezone.now()
        plan.calendar_entry = entry
        plan.save(
            update_fields=[
                "status",
                "accepted_by",
                "accepted_at",
                "calendar_entry",
                "updated_at",
            ]
        )
        _audit(
            "playbook.plan.accept",
            actor=user,
            target_type="playbook.challengeplan",
            target_id=plan.pk,
            calendar_entry_id=entry.pk,
        )
        return plan


def cancel_plan(*, plan, user):
    _require_owner(plan.clubroom, user)
    if plan.status not in {"pending", "accepted"}:
        raise ValidationError("Dieser Termin kann nicht mehr abgesagt werden.")
    from apps.playbook.models import ChallengePlan

    with transaction.atomic():
        plan = ChallengePlan.objects.select_for_update().get(pk=plan.pk)
        if plan.calendar_entry_id:
            plan.calendar_entry.delete()
        plan.calendar_entry = None
        plan.status = "cancelled"
        plan.cancelled_at = timezone.now()
        plan.save(update_fields=["status", "cancelled_at", "calendar_entry", "updated_at"])
        _audit(
            "playbook.plan.cancel",
            actor=user,
            target_type="playbook.challengeplan",
            target_id=plan.pk,
        )
        return plan


def start_planned(*, plan, user):
    _require_owner(plan.clubroom, user)
    if plan.status != "accepted":
        raise ValidationError("Nur angenommene Termine können gestartet werden.")
    if plan.scheduled_for > timezone.now():
        raise ValidationError("Dieser Termin liegt noch in der Zukunft.")
    run = start_challenge(clubroom=plan.clubroom, challenge=plan.challenge, user=user)
    plan.run = run
    plan.status = "started"
    plan.save(update_fields=["run", "status", "updated_at"])
    return run


def mission_recipient(*, clubroom, user):
    return (
        clubroom.active_memberships()
        .filter(role=OWNER)
        .exclude(user=user)
        .select_related("user")
        .first()
    )


def create_mission(*, clubroom, creator, text):
    _require_owner(clubroom, creator)
    recipient = mission_recipient(clubroom=clubroom, user=creator)
    if recipient is None:
        raise ValidationError("Für die Flüsterpost braucht ihr eine zweite Hauptperson.")
    from apps.playbook.models import MISSION_PENDING, SecretMission

    mission = SecretMission.objects.create(
        clubroom=clubroom,
        created_by=creator,
        assigned_to=recipient.user,
        text=text.strip(),
        status=MISSION_PENDING,
    )
    _audit(
        "playbook.mission.propose",
        actor=creator,
        target_type="playbook.secretmission",
        target_id=mission.pk,
        challenge_id=None,
    )
    record_event(
        clubroom=clubroom,
        event_type=EVENT_MISSION_PROPOSED,
        actor=creator,
        target_type="playbook.secretmission",
        target_id=mission.pk,
        metadata={"mission_id": mission.pk, "status": mission.status},
        notify_user_ids=[recipient.user_id],
    )
    return mission


def respond_mission(*, mission, user, accept: bool):
    _require_owner(mission.clubroom, user)
    if mission.assigned_to_id != user.id:
        raise ValidationError("Dieser Auftrag ist nicht für dich bestimmt.")
    if mission.status != "pending":
        raise ValidationError("Dieser Auftrag ist bereits beantwortet.")
    mission.status = "accepted" if accept else "declined"
    mission.responded_at = timezone.now()
    mission.save(update_fields=["status", "responded_at", "updated_at"])
    event = EVENT_MISSION_ACCEPTED if accept else EVENT_MISSION_DECLINED
    record_event(
        clubroom=mission.clubroom,
        event_type=event,
        actor=user,
        target_type="playbook.secretmission",
        target_id=mission.pk,
        metadata={"mission_id": mission.pk, "status": mission.status},
        notify_user_ids=[mission.created_by_id],
    )
    return mission


def complete_mission(*, mission, user):
    _require_owner(mission.clubroom, user)
    if mission.assigned_to_id != user.id or mission.status != "accepted":
        raise ValidationError("Dieser Auftrag kann gerade nicht abgeschlossen werden.")
    mission.status = "completed"
    mission.completed_at = timezone.now()
    mission.save(update_fields=["status", "completed_at", "updated_at"])
    record_event(
        clubroom=mission.clubroom,
        event_type=EVENT_MISSION_COMPLETED,
        actor=user,
        target_type="playbook.secretmission",
        target_id=mission.pk,
        metadata={"mission_id": mission.pk, "status": mission.status},
        notify_user_ids=[mission.created_by_id],
    )
    return mission
