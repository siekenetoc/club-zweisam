from django.core.exceptions import ValidationError
from django.db.models import Q
from django.utils import timezone

from apps.capsules.models import (
    CONDITION_AFTER_CONFLICT,
    CONDITION_CHECKIN_LOW,
    CONDITION_MANUAL,
    OPEN_VIA_CONDITION,
    OPEN_VIA_OVERRIDE,
    OPEN_VIA_UNLOCK,
    UNLOCK_CONDITION,
    UNLOCK_DATE,
    CapsuleConditionOptIn,
    TimeCapsule,
)
from apps.clubroom.models import Membership
from apps.clubroom.permissions import OWNER
from apps.core.audit import AuditEntry
from apps.feed.models import (
    EVENT_CAPSULE_OPENED,
    EVENT_CAPSULE_READY,
    EVENT_CAPSULE_REVOKED,
    EVENT_CAPSULE_SEALED,
)
from apps.feed.services import record_event


def _owner_membership(clubroom, user, *, write=True) -> Membership:
    membership = Membership.objects.filter(
        clubroom=clubroom, user=user, revoked_at__isnull=True, role=OWNER
    ).first()
    if membership is None or not membership.has_module_access("capsules"):
        raise ValidationError("Kein Zugriff auf Zeitkapseln.")
    if write and not membership.can_write_module("capsules"):
        raise ValidationError("Kein Schreibzugriff auf Zeitkapseln.")
    return membership


def _audit(action, capsule, actor):
    return AuditEntry.objects.create(
        actor=actor,
        action=action,
        target_type="capsules.timecapsule",
        target_id=str(capsule.pk),
        metadata={"clubroom_id": capsule.clubroom_id},
    )


def create_capsule(
    *,
    clubroom,
    author,
    recipient,
    kind,
    content,
    unlock_at=None,
    reason="",
    unlock_mode=UNLOCK_DATE,
    condition_type=CONDITION_MANUAL,
    condition_threshold=None,
):
    _owner_membership(clubroom, author)
    _owner_membership(clubroom, recipient, write=False)
    if author.id == recipient.id:
        raise ValidationError("Du kannst dir nicht selbst eine Kapsel schicken.")
    if unlock_mode not in {UNLOCK_DATE, UNLOCK_CONDITION}:
        raise ValidationError("Unbekannter Öffnungsmodus.")
    if unlock_mode == UNLOCK_DATE:
        if unlock_at is None or unlock_at <= timezone.now():
            raise ValidationError("Das Öffnungsdatum muss in der Zukunft liegen.")
        condition_type = CONDITION_MANUAL
        condition_threshold = None
    else:
        unlock_at = None
        if condition_type not in {
            CONDITION_MANUAL,
            CONDITION_CHECKIN_LOW,
            CONDITION_AFTER_CONFLICT,
        }:
            raise ValidationError("Unbekannte Bedingung.")
        if condition_type == CONDITION_CHECKIN_LOW:
            if condition_threshold is None or not 1 <= condition_threshold <= 5:
                raise ValidationError("Bitte eine Schwelle zwischen 1 und 5 wählen.")
        else:
            condition_threshold = None
    content = content.strip()
    if len(content) < 2:
        raise ValidationError("Der Inhalt darf nicht leer sein.")
    capsule = TimeCapsule.objects.create(
        clubroom=clubroom,
        author=author,
        recipient=recipient,
        kind=kind,
        content=content,
        unlock_at=unlock_at,
        reason=reason.strip(),
        unlock_mode=unlock_mode,
        condition_type=condition_type,
        condition_threshold=condition_threshold,
    )
    _audit("capsules.sealed", capsule, author)
    record_event(
        clubroom=clubroom,
        event_type=EVENT_CAPSULE_SEALED,
        actor=author,
        target_type="capsules.timecapsule",
        target_id=capsule.pk,
        notify_user_ids=[recipient.pk],
    )
    return capsule


def open_capsule(*, capsule: TimeCapsule, user, override=False):
    _owner_membership(capsule.clubroom, user, write=False)
    if capsule.recipient_id != user.id:
        raise ValidationError("Nur die Empfängerperson kann diese Kapsel öffnen.")
    if capsule.unlock_mode == UNLOCK_DATE:
        if not capsule.is_openable:
            raise ValidationError("Diese Kapsel ist noch nicht bereit.")
        reason = OPEN_VIA_UNLOCK
        action = "capsules.opened"
    elif capsule.condition_type == CONDITION_MANUAL or capsule.condition_met_at is not None:
        if capsule.is_opened or capsule.is_revoked:
            raise ValidationError("Diese Kapsel ist nicht mehr verfügbar.")
        reason = OPEN_VIA_CONDITION
        action = "capsules.opened"
    elif override:
        reason = OPEN_VIA_OVERRIDE
        action = "capsules.opened_override"
    else:
        raise ValidationError("Diese Kapsel wartet noch auf ihren Moment.")
    capsule.opened_at = timezone.now()
    capsule.open_reason = reason
    capsule.save(update_fields=["opened_at", "open_reason", "updated_at"])
    _audit(action, capsule, user)
    if capsule.unlock_mode == UNLOCK_DATE:
        record_event(
            clubroom=capsule.clubroom,
            event_type=EVENT_CAPSULE_OPENED,
            actor=user,
            target_type="capsules.timecapsule",
            target_id=capsule.pk,
            notify=False,
        )
    return capsule


def revoke_capsule(*, capsule: TimeCapsule, user):
    _owner_membership(capsule.clubroom, user)
    if capsule.author_id != user.id:
        raise ValidationError("Nur die Verfasserperson kann die Kapsel widerrufen.")
    if capsule.is_opened:
        raise ValidationError("Eine geöffnete Kapsel kann nicht widerrufen werden.")
    capsule.revoked_at = timezone.now()
    capsule.save(update_fields=["revoked_at", "updated_at"])
    _audit("capsules.revoked", capsule, user)
    record_event(
        clubroom=capsule.clubroom,
        event_type=EVENT_CAPSULE_REVOKED,
        actor=user,
        target_type="capsules.timecapsule",
        target_id=capsule.pk,
        notify_user_ids=[capsule.recipient_id],
    )
    return capsule


def delete_capsule(*, capsule: TimeCapsule, user):
    _owner_membership(capsule.clubroom, user)
    if user.id not in {capsule.author_id, capsule.recipient_id}:
        raise ValidationError("Kein Zugriff auf diese Kapsel.")
    if not capsule.opened_at:
        raise ValidationError("Versiegelte Kapseln können nur widerrufen werden.")
    _audit("capsules.deleted", capsule, user)
    capsule.delete()


def sealed_for(*, clubroom, user):
    return TimeCapsule.objects.filter(
        clubroom=clubroom,
        recipient=user,
        unlock_at__gt=timezone.now(),
        revoked_at__isnull=True,
        opened_at__isnull=True,
        unlock_mode=UNLOCK_DATE,
    ).select_related("author")


def openable_for(*, clubroom, user):
    now = timezone.now()
    return TimeCapsule.objects.filter(
        Q(unlock_mode=UNLOCK_DATE, unlock_at__lte=now)
        | Q(unlock_mode=UNLOCK_CONDITION, condition_type=CONDITION_MANUAL)
        | Q(unlock_mode=UNLOCK_CONDITION, condition_met_at__isnull=False),
        clubroom=clubroom,
        recipient=user,
        revoked_at__isnull=True,
        opened_at__isnull=True,
    ).select_related("author")


def waiting_conditions_for(*, clubroom, user):
    return (
        TimeCapsule.objects.filter(
            clubroom=clubroom,
            recipient=user,
            revoked_at__isnull=True,
            opened_at__isnull=True,
            unlock_mode=UNLOCK_CONDITION,
            condition_met_at__isnull=True,
        )
        .exclude(condition_type=CONDITION_MANUAL)
        .select_related("author")
    )


def opened_for(*, clubroom, user):
    return TimeCapsule.objects.filter(
        Q(author=user) | Q(recipient=user),
        clubroom=clubroom,
        opened_at__isnull=False,
    ).select_related("author", "recipient")


def notify_due_capsules(*, clubroom=None) -> int:
    now = timezone.now()
    capsules = TimeCapsule.objects.filter(
        unlock_mode=UNLOCK_DATE,
        unlock_at__lte=now,
        opened_at__isnull=True,
        revoked_at__isnull=True,
        ready_notified_at__isnull=True,
    ).select_related("clubroom", "author", "recipient")
    if clubroom is not None:
        capsules = capsules.filter(clubroom=clubroom)
    sent = 0
    for capsule in capsules:
        capsule.ready_notified_at = now
        capsule.save(update_fields=["ready_notified_at", "updated_at"])
        record_event(
            clubroom=capsule.clubroom,
            event_type=EVENT_CAPSULE_READY,
            actor=None,
            target_type="capsules.timecapsule",
            target_id=capsule.pk,
            metadata={"capsule_id": capsule.pk},
            notify_user_ids=[capsule.recipient_id],
        )
        sent += 1
    return sent


def capsule_condition_opted_in(*, clubroom, user) -> bool:
    return CapsuleConditionOptIn.objects.filter(clubroom=clubroom, user=user).exists()


def toggle_capsule_condition_opt_in(*, clubroom, user, enabled: bool):
    _owner_membership(clubroom, user, write=False)
    if enabled:
        CapsuleConditionOptIn.objects.get_or_create(clubroom=clubroom, user=user)
    else:
        CapsuleConditionOptIn.objects.filter(clubroom=clubroom, user=user).delete()


def mark_condition_met(*, clubroom, user, condition_type, value=None) -> int:
    if condition_type == CONDITION_CHECKIN_LOW and value is None:
        return 0
    if not capsule_condition_opted_in(clubroom=clubroom, user=user):
        return 0
    capsules = TimeCapsule.objects.filter(
        clubroom=clubroom,
        recipient=user,
        revoked_at__isnull=True,
        opened_at__isnull=True,
        unlock_mode=UNLOCK_CONDITION,
        condition_type=condition_type,
        condition_met_at__isnull=True,
    )
    if condition_type == CONDITION_CHECKIN_LOW:
        capsules = capsules.filter(condition_threshold__gte=value)
    updated = 0
    for capsule in capsules:
        capsule.condition_met_at = timezone.now()
        capsule.save(update_fields=["condition_met_at", "updated_at"])
        _audit("capsules.condition_met", capsule, None)
        updated += 1
    return updated
