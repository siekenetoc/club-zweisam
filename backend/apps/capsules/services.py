from django.core.exceptions import ValidationError
from django.db.models import Q
from django.utils import timezone

from apps.capsules.models import TimeCapsule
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


def create_capsule(*, clubroom, author, recipient, kind, content, unlock_at, reason=""):
    _owner_membership(clubroom, author)
    _owner_membership(clubroom, recipient, write=False)
    if author.id == recipient.id:
        raise ValidationError("Du kannst dir nicht selbst eine Kapsel schicken.")
    if unlock_at <= timezone.now():
        raise ValidationError("Das Öffnungsdatum muss in der Zukunft liegen.")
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


def open_capsule(*, capsule: TimeCapsule, user):
    _owner_membership(capsule.clubroom, user, write=False)
    if capsule.recipient_id != user.id:
        raise ValidationError("Nur die Empfängerperson kann diese Kapsel öffnen.")
    if not capsule.is_openable:
        raise ValidationError("Diese Kapsel ist noch nicht bereit.")
    capsule.opened_at = timezone.now()
    capsule.save(update_fields=["opened_at", "updated_at"])
    _audit("capsules.opened", capsule, user)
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
        revoked_at__isnull=True,
        opened_at__isnull=True,
        unlock_at__gt=timezone.now(),
    ).select_related("author")


def openable_for(*, clubroom, user):
    return TimeCapsule.objects.filter(
        clubroom=clubroom,
        recipient=user,
        revoked_at__isnull=True,
        opened_at__isnull=True,
        unlock_at__lte=timezone.now(),
    ).select_related("author")


def opened_for(*, clubroom, user):
    return TimeCapsule.objects.filter(
        Q(author=user) | Q(recipient=user),
        clubroom=clubroom,
        opened_at__isnull=False,
    ).select_related("author", "recipient")


def notify_due_capsules(*, clubroom=None) -> int:
    now = timezone.now()
    capsules = TimeCapsule.objects.filter(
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
