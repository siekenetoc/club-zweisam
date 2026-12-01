from datetime import timedelta

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.urls import reverse
from django.utils import timezone

from apps.calendar.models import CATEGORY_TALK, CalendarEntry
from apps.clubroom.models import Membership
from apps.clubroom.permissions import OWNER
from apps.deep_talk.models import (
    INVITATION_ACCEPTED,
    INVITATION_CANCELLED,
    INVITATION_DECLINED,
    INVITATION_OPENED,
    INVITATION_PROPOSED,
    MODE_REPAIR,
    MODE_TALK,
    PARTICIPANT_ACCOMPANIST,
    PARTICIPANT_OWNER,
    PROMPTS_BY_MODE,
    TalkInvitation,
    TalkNote,
    TalkParticipant,
    TalkPrompt,
    TalkSession,
)
from apps.feed.models import (
    EVENT_TALK_ACCEPTED,
    EVENT_TALK_CANCELLED,
    EVENT_TALK_DECLINED,
    EVENT_TALK_ENDED,
    EVENT_TALK_INVITED,
    EVENT_TALK_STARTED,
)
from apps.feed.services import notify_members, record_event

TALK_MODES = {MODE_TALK, MODE_REPAIR}
PRESENCE_WINDOW_SECONDS = 60
PRESENCE_TOUCH_SECONDS = 30
WAITING_SESSION_MAX_AGE = timedelta(hours=24)


def _prompt_texts_for_session(*, clubroom, mode, session_id) -> list[str]:
    from django.conf import settings

    if not getattr(settings, "CONTENT_ROTATION_ENABLED", True):
        return list(PROMPTS_BY_MODE.get(mode, ()))
    from apps.content_studio.services.rotation import pick_for_clubroom

    picked = pick_for_clubroom(
        clubroom,
        "deep_talk.prompt",
        limit=6,
        filters={"mode": mode},
        seed=str(session_id),
        context="deep_talk.start",
    )
    if picked:
        return [prompt.text for prompt in picked]
    return list(PROMPTS_BY_MODE.get(mode, ()))


def _membership(clubroom, user, module: str = "deep_talk") -> Membership:
    membership = (
        Membership.objects.filter(clubroom=clubroom, user=user, revoked_at__isnull=True)
        .select_related("user", "clubroom")
        .first()
    )
    if membership is None or not membership.has_module_access(module):
        raise ValidationError("Kein Zugriff auf dieses Modul.")
    return membership


def _require_owner(clubroom, user) -> Membership:
    membership = _membership(clubroom, user)
    if membership.role != OWNER:
        raise ValidationError("Nur Hauptmitglieder können Deep Talk planen.")
    return membership


def _require_session_access(session: TalkSession, user) -> Membership:
    membership = _membership(session.clubroom, user)
    if not can_view_session(session, user):
        raise ValidationError("Kein Zugriff auf diese Sitzung.")
    return membership


def _owner_ids(clubroom, *, exclude_user_id=None):
    queryset = Membership.objects.filter(clubroom=clubroom, role=OWNER, revoked_at__isnull=True)
    if exclude_user_id is not None:
        queryset = queryset.exclude(user_id=exclude_user_id)
    return list(queryset.values_list("user_id", flat=True))


def _invitation_recipient_ids(invitation: TalkInvitation):
    return set(_owner_ids(invitation.clubroom)) | set(
        invitation.accompanists.values_list("pk", flat=True)
    )


def _session_recipient_ids(session: TalkSession, *, only_unjoined: bool = False):
    queryset = session.participants.all()
    if only_unjoined:
        queryset = queryset.filter(joined_at__isnull=True)
    return set(queryset.values_list("user_id", flat=True))


def _safe_mode_blocks_feed_chat(clubroom, actor) -> bool:
    return (
        Membership.objects.filter(
            clubroom=clubroom,
            role=OWNER,
            revoked_at__isnull=True,
            user__is_safe_mode_active=True,
        )
        .exclude(user=actor)
        .exists()
    )


def _announce_feed_chat(
    *,
    clubroom,
    event_type: str,
    actor,
    recipient_ids,
    link_path: str,
    chat_notice: str,
    chat_link_label: str,
    target_type: str,
    target_id,
):
    recipient_ids = [user_id for user_id in recipient_ids if user_id != actor.pk]
    if not recipient_ids:
        return None
    if _safe_mode_blocks_feed_chat(clubroom, actor):
        return notify_members(
            clubroom=clubroom,
            event_type=event_type,
            exclude_user=actor,
            user_ids=recipient_ids,
            link_path=link_path,
        )
    return record_event(
        clubroom=clubroom,
        event_type=event_type,
        actor=actor,
        target_type=target_type,
        target_id=target_id,
        notify_user_ids=recipient_ids,
        link_path=link_path,
        chat_notice=chat_notice,
        chat_link_label=chat_link_label,
    )


def _notify_only(*, clubroom, event_type: str, actor, recipient_ids, link_path: str):
    recipient_ids = [user_id for user_id in recipient_ids if user_id != actor.pk]
    if not recipient_ids:
        return 0
    return notify_members(
        clubroom=clubroom,
        event_type=event_type,
        exclude_user=actor,
        user_ids=recipient_ids,
        link_path=link_path,
    )


def eligible_accompanists(clubroom):
    from django.contrib.auth import get_user_model

    memberships = (
        Membership.objects.filter(
            clubroom=clubroom,
            revoked_at__isnull=True,
        )
        .exclude(role=OWNER)
        .select_related("user")
    )
    user_ids = [
        membership.user_id
        for membership in memberships
        if membership.has_module_access("deep_talk")
    ]
    return get_user_model().objects.filter(pk__in=user_ids).order_by("username")


def _clean_accompanist_ids(clubroom, accompanist_ids) -> list[int]:
    if not accompanist_ids:
        return []
    ids = {int(user_id) for user_id in accompanist_ids}
    memberships = Membership.objects.filter(
        clubroom=clubroom,
        revoked_at__isnull=True,
        user_id__in=ids,
    ).select_related("user")
    allowed = {
        membership.user_id
        for membership in memberships
        if membership.role != OWNER and membership.has_module_access("deep_talk")
    }
    if ids - allowed:
        raise ValidationError("Mindestens eine Begleitung ist nicht zulässig.")
    return sorted(allowed)


def visible_invitations(clubroom, user):
    membership = _membership(clubroom, user)
    queryset = TalkInvitation.objects.filter(clubroom=clubroom).select_related(
        "proposed_by", "responded_by", "session"
    )
    if membership.role != OWNER:
        queryset = queryset.filter(accompanists=user)
    return queryset.distinct()


def visible_sessions(clubroom, user):
    membership = _membership(clubroom, user)
    queryset = TalkSession.objects.filter(
        clubroom=clubroom, mode__in=[MODE_TALK, MODE_REPAIR]
    ).select_related("started_by")
    if membership.role != OWNER:
        queryset = queryset.filter(participants__user=user)
    return queryset.distinct()


def can_view_invitation(invitation: TalkInvitation, user) -> bool:
    membership = Membership.objects.filter(
        clubroom=invitation.clubroom, user=user, revoked_at__isnull=True
    ).first()
    if membership is None or not membership.has_module_access("deep_talk"):
        return False
    if membership.role == OWNER:
        return True
    return invitation.accompanists.filter(pk=user.pk).exists()


def can_view_session(session: TalkSession, user) -> bool:
    membership = Membership.objects.filter(
        clubroom=session.clubroom, user=user, revoked_at__isnull=True
    ).first()
    if membership is None or not membership.has_module_access("deep_talk"):
        return False
    if membership.role == OWNER:
        return True
    return session.participants.filter(user=user).exists()


def active_session(clubroom, mode: str):
    return (
        TalkSession.objects.filter(clubroom=clubroom, mode=mode, ended_at__isnull=True)
        .select_related("started_by")
        .first()
    )


def active_sessions(clubroom, user=None):
    queryset = TalkSession.objects.filter(clubroom=clubroom, ended_at__isnull=True).select_related(
        "started_by"
    )
    if user is not None:
        membership = Membership.objects.filter(
            clubroom=clubroom, user=user, revoked_at__isnull=True
        ).first()
        if membership is None:
            return queryset.none()
        if membership.role != OWNER:
            queryset = queryset.filter(participants__user=user)
    return queryset.distinct()


def history(clubroom, limit: int = 10, user=None):
    queryset = TalkSession.objects.filter(clubroom=clubroom, mode__in=[MODE_TALK, MODE_REPAIR])
    if user is not None:
        membership = Membership.objects.filter(
            clubroom=clubroom, user=user, revoked_at__isnull=True
        ).first()
        if membership is None:
            return queryset.none()[:limit]
        if membership.role != OWNER:
            queryset = queryset.filter(participants__user=user)
    return queryset.distinct()[:limit]


def _ensure_participants(
    session: TalkSession,
    *,
    opener=None,
    accompanist_ids=(),
):
    now = timezone.now()
    owner_ids = _owner_ids(session.clubroom)
    for user_id in owner_ids:
        participant, created = TalkParticipant.objects.get_or_create(
            session=session,
            user_id=user_id,
            defaults={
                "role": PARTICIPANT_OWNER,
                "invited_at": now,
            },
        )
        changed = False
        if created:
            changed = False
        if opener is not None and user_id == opener.pk and participant.joined_at is None:
            participant.joined_at = now
            participant.last_seen_at = now
            changed = True
        if changed:
            participant.save(update_fields=["joined_at", "last_seen_at", "updated_at"])
    for user_id in accompanist_ids:
        participant, created = TalkParticipant.objects.get_or_create(
            session=session,
            user_id=user_id,
            defaults={
                "role": PARTICIPANT_ACCOMPANIST,
                "invited_at": now,
            },
        )
        changed = False
        if opener is not None and user_id == opener.pk and participant.joined_at is None:
            participant.joined_at = now
            participant.last_seen_at = now
            changed = True
        if changed:
            participant.save(update_fields=["joined_at", "last_seen_at", "updated_at"])
    return session.participants.all()


def touch_participant(session: TalkSession, user):
    membership = _require_session_access(session, user)
    role = PARTICIPANT_OWNER if membership.role == OWNER else PARTICIPANT_ACCOMPANIST
    now = timezone.now()
    participant, _created = TalkParticipant.objects.get_or_create(
        session=session,
        user=user,
        defaults={"role": role, "invited_at": now},
    )
    changed = False
    if participant.joined_at is None:
        participant.joined_at = now
        changed = True
    if participant.last_seen_at is None or (
        (now - participant.last_seen_at).total_seconds() >= PRESENCE_TOUCH_SECONDS
    ):
        participant.last_seen_at = now
        changed = True
    if changed:
        participant.save(update_fields=["joined_at", "last_seen_at", "updated_at"])
    return participant


def session_presence(session: TalkSession):
    participants = list(session.participants.select_related("user").order_by("role", "invited_at"))
    owners = [item for item in participants if item.role == PARTICIPANT_OWNER]
    accompanists = [item for item in participants if item.role == PARTICIPANT_ACCOMPANIST]
    owners_joined = bool(owners) and all(item.joined_at for item in owners)
    owners_present = [item for item in owners if item.is_present]
    return {
        "participants": participants,
        "owners": owners,
        "accompanists": accompanists,
        "owners_joined": owners_joined,
        "owners_present": owners_present,
        "waiting": session.is_active and not owners_joined,
        "connected": session.is_active and owners_joined and len(owners_present) >= 2,
        "missing_owners": [item for item in owners if item.joined_at is None],
    }


def plan_invitation(
    *,
    clubroom,
    user,
    mode: str,
    scheduled_for,
    note: str = "",
    accompanist_ids=(),
) -> TalkInvitation:
    _require_owner(clubroom, user)
    if mode not in TALK_MODES:
        raise ValidationError("Unbekannter Modus.")
    if scheduled_for is None:
        raise ValidationError("Bitte einen Termin wählen.")
    if scheduled_for < timezone.now() - timedelta(minutes=5):
        raise ValidationError("Der Termin muss in der Zukunft liegen.")
    accompanist_ids = _clean_accompanist_ids(clubroom, accompanist_ids)
    with transaction.atomic():
        if TalkInvitation.objects.filter(
            clubroom=clubroom,
            mode=mode,
            status__in=[INVITATION_PROPOSED, INVITATION_ACCEPTED],
        ).exists():
            raise ValidationError("Für diesen Modus gibt es bereits eine offene Einladung.")
        try:
            invitation = TalkInvitation.objects.create(
                clubroom=clubroom,
                proposed_by=user,
                mode=mode,
                scheduled_for=scheduled_for,
                note=note.strip(),
            )
        except IntegrityError as exc:
            raise ValidationError(
                "Für diesen Modus gibt es bereits eine offene Einladung."
            ) from exc
        if accompanist_ids:
            invitation.accompanists.set(accompanist_ids)
        _announce_feed_chat(
            clubroom=clubroom,
            event_type=EVENT_TALK_INVITED,
            actor=user,
            recipient_ids=_invitation_recipient_ids(invitation),
            link_path=reverse("deep_talk:invitation", kwargs={"pk": invitation.pk}),
            chat_notice="Ein Deep Talk wurde geplant.",
            chat_link_label="Zur Einladung",
            target_type="deep_talk.invitation",
            target_id=invitation.pk,
        )
    return invitation


def _locked_invitation(invitation: TalkInvitation) -> TalkInvitation:
    return (
        TalkInvitation.objects.select_for_update()
        .select_related("clubroom", "proposed_by", "session")
        .get(pk=invitation.pk)
    )


def accept_invitation(*, invitation: TalkInvitation, user) -> TalkInvitation:
    membership = _require_owner(invitation.clubroom, user)
    if membership.role != OWNER:
        raise ValidationError("Nur Hauptmitglieder können annehmen.")
    if invitation.proposed_by_id == user.id:
        raise ValidationError("Die Antwort muss von der anderen Person kommen.")
    with transaction.atomic():
        invitation = _locked_invitation(invitation)
        if invitation.status != INVITATION_PROPOSED:
            raise ValidationError("Diese Einladung ist nicht mehr offen.")
        invitation.status = INVITATION_ACCEPTED
        invitation.responded_by = user
        invitation.responded_at = timezone.now()
        invitation.save(update_fields=["status", "responded_by", "responded_at", "updated_at"])
        invitation.calendar_entry = CalendarEntry.objects.create(
            clubroom=invitation.clubroom,
            created_by=user,
            kind="event",
            category=CATEGORY_TALK,
            title="Deep Talk",
            description="",
            start_at=invitation.scheduled_for,
            end_at=invitation.scheduled_for + timedelta(hours=1),
        )
        invitation.save(update_fields=["calendar_entry", "updated_at"])
        _notify_only(
            clubroom=invitation.clubroom,
            event_type=EVENT_TALK_ACCEPTED,
            actor=user,
            recipient_ids=_invitation_recipient_ids(invitation),
            link_path=reverse("deep_talk:invitation", kwargs={"pk": invitation.pk}),
        )
    return invitation


def decline_invitation(*, invitation: TalkInvitation, user) -> TalkInvitation:
    _require_owner(invitation.clubroom, user)
    if invitation.proposed_by_id == user.id:
        raise ValidationError("Die Antwort muss von der anderen Person kommen.")
    with transaction.atomic():
        invitation = _locked_invitation(invitation)
        if invitation.status != INVITATION_PROPOSED:
            raise ValidationError("Diese Einladung ist nicht mehr offen.")
        invitation.status = INVITATION_DECLINED
        invitation.responded_by = user
        invitation.responded_at = timezone.now()
        invitation.save(update_fields=["status", "responded_by", "responded_at", "updated_at"])
        _notify_only(
            clubroom=invitation.clubroom,
            event_type=EVENT_TALK_DECLINED,
            actor=user,
            recipient_ids=_invitation_recipient_ids(invitation),
            link_path=reverse("deep_talk:invitation", kwargs={"pk": invitation.pk}),
        )
    return invitation


def cancel_invitation(*, invitation: TalkInvitation, user) -> TalkInvitation:
    _require_owner(invitation.clubroom, user)
    with transaction.atomic():
        invitation = _locked_invitation(invitation)
        if invitation.proposed_by_id != user.id:
            raise ValidationError("Nur die einladende Person kann absagen.")
        if invitation.status not in {INVITATION_PROPOSED, INVITATION_ACCEPTED}:
            raise ValidationError("Diese Einladung kann nicht abgesagt werden.")
        if invitation.session_id is not None or invitation.status == INVITATION_OPENED:
            raise ValidationError("Die Session läuft bereits. Beende stattdessen die Sitzung.")
        if invitation.calendar_entry_id:
            invitation.calendar_entry.delete()
            invitation.calendar_entry = None
        invitation.status = INVITATION_CANCELLED
        invitation.responded_by = user
        invitation.responded_at = timezone.now()
        invitation.save(
            update_fields=[
                "status",
                "responded_by",
                "responded_at",
                "calendar_entry",
                "updated_at",
            ]
        )
        _notify_only(
            clubroom=invitation.clubroom,
            event_type=EVENT_TALK_CANCELLED,
            actor=user,
            recipient_ids=_invitation_recipient_ids(invitation),
            link_path=reverse("deep_talk:invitation", kwargs={"pk": invitation.pk}),
        )
    return invitation


def open_invitation(*, invitation: TalkInvitation, user) -> TalkSession:
    if not can_view_invitation(invitation, user):
        raise ValidationError("Kein Zugriff auf diese Einladung.")
    with transaction.atomic():
        invitation = _locked_invitation(invitation)
        if invitation.status == INVITATION_OPENED and invitation.session_id:
            touch_participant(invitation.session, user)
            return invitation.session
        if invitation.status != INVITATION_ACCEPTED:
            raise ValidationError("Diese Einladung ist noch nicht angenommen.")
        session = (
            TalkSession.objects.select_for_update()
            .filter(
                clubroom=invitation.clubroom,
                mode=invitation.mode,
                ended_at__isnull=True,
            )
            .first()
        )
        created = False
        if session is None:
            session = TalkSession.objects.create(
                clubroom=invitation.clubroom,
                mode=invitation.mode,
                started_by=user,
            )
            TalkPrompt.objects.bulk_create(
                [
                    TalkPrompt(session=session, text=text)
                    for text in _prompt_texts_for_session(
                        clubroom=session.clubroom,
                        mode=invitation.mode,
                        session_id=session.pk,
                    )
                ]
            )
            created = True
        invitation.session = session
        invitation.status = INVITATION_OPENED
        invitation.save(update_fields=["session", "status", "updated_at"])
        _ensure_participants(
            session,
            opener=user,
            accompanist_ids=invitation.accompanists.values_list("pk", flat=True),
        )
        session_path = reverse("deep_talk:session", kwargs={"pk": session.pk})
        recipient_ids = _session_recipient_ids(session, only_unjoined=True)
        if created:
            _announce_feed_chat(
                clubroom=session.clubroom,
                event_type=EVENT_TALK_STARTED,
                actor=user,
                recipient_ids=recipient_ids,
                link_path=session_path,
                chat_notice="Ein Deep Talk wurde gestartet.",
                chat_link_label="Zur Session",
                target_type="deep_talk.session",
                target_id=session.pk,
            )
        else:
            _notify_only(
                clubroom=session.clubroom,
                event_type=EVENT_TALK_STARTED,
                actor=user,
                recipient_ids=recipient_ids,
                link_path=session_path,
            )
        return session


def start_spontaneous(
    *,
    clubroom,
    user,
    mode: str,
    accompanist_ids=(),
) -> TalkSession:
    _require_owner(clubroom, user)
    if mode not in TALK_MODES:
        raise ValidationError("Unbekannter Modus.")
    accompanist_ids = _clean_accompanist_ids(clubroom, accompanist_ids)
    with transaction.atomic():
        session = (
            TalkSession.objects.select_for_update()
            .filter(clubroom=clubroom, mode=mode, ended_at__isnull=True)
            .first()
        )
        if session is not None:
            existing_ids = set(session.participants.values_list("user_id", flat=True))
            new_accompanist_ids = [
                user_id for user_id in accompanist_ids if user_id not in existing_ids
            ]
            _ensure_participants(session, opener=user, accompanist_ids=accompanist_ids)
            touch_participant(session, user)
            if new_accompanist_ids:
                _notify_only(
                    clubroom=clubroom,
                    event_type=EVENT_TALK_STARTED,
                    actor=user,
                    recipient_ids=new_accompanist_ids,
                    link_path=reverse("deep_talk:session", kwargs={"pk": session.pk}),
                )
            return session
        session = TalkSession.objects.create(clubroom=clubroom, mode=mode, started_by=user)
        TalkPrompt.objects.bulk_create(
            [
                TalkPrompt(session=session, text=text)
                for text in _prompt_texts_for_session(
                    clubroom=clubroom,
                    mode=mode,
                    session_id=session.pk,
                )
            ]
        )
        _ensure_participants(session, opener=user, accompanist_ids=accompanist_ids)
        _announce_feed_chat(
            clubroom=clubroom,
            event_type=EVENT_TALK_STARTED,
            actor=user,
            recipient_ids=_session_recipient_ids(session, only_unjoined=True),
            link_path=reverse("deep_talk:session", kwargs={"pk": session.pk}),
            chat_notice="Ein Deep Talk wurde gestartet.",
            chat_link_label="Zur Session",
            target_type="deep_talk.session",
            target_id=session.pk,
        )
        return session


def start_session(*, clubroom, user, mode: str) -> TalkSession:
    return start_spontaneous(clubroom=clubroom, user=user, mode=mode)


def expire_waiting_sessions(clubroom):
    cutoff = timezone.now() - WAITING_SESSION_MAX_AGE
    expired = 0
    for session in TalkSession.objects.filter(
        clubroom=clubroom, ended_at__isnull=True, started_at__lt=cutoff
    ):
        presence = session_presence(session)
        if not presence["owners_joined"]:
            session.ended_at = timezone.now()
            session.save(update_fields=["ended_at", "updated_at"])
            expired += 1
    return expired


def toggle_prompt(*, session: TalkSession, prompt_id: int, user) -> TalkPrompt:
    _require_session_access(session, user)
    if not session.is_active:
        raise ValidationError("Diese Sitzung ist bereits beendet.")
    prompt = session.prompts.filter(pk=prompt_id).first()
    if prompt is None:
        raise ValidationError("Diese Leitfrage gehört nicht zur Sitzung.")
    prompt.answered = not prompt.answered
    prompt.save(update_fields=["answered"])
    return prompt


def pause_session(*, session: TalkSession, user) -> TalkSession:
    _require_session_access(session, user)
    if not session.is_active:
        raise ValidationError("Diese Sitzung ist bereits beendet.")
    if session.is_paused:
        return session
    session.timeout_at = timezone.now()
    session.timeout_by = user
    session.save(update_fields=["timeout_at", "timeout_by", "updated_at"])
    return session


def resume_session(*, session: TalkSession, user) -> TalkSession:
    _require_session_access(session, user)
    if not session.is_active:
        raise ValidationError("Diese Sitzung ist bereits beendet.")
    session.timeout_at = None
    session.timeout_by = None
    session.save(update_fields=["timeout_at", "timeout_by", "updated_at"])
    return session


def end_session(*, session: TalkSession, user) -> TalkSession:
    _require_session_access(session, user)
    if not session.is_active:
        return session
    with transaction.atomic():
        session = TalkSession.objects.select_for_update().get(pk=session.pk)
        if not session.is_active:
            return session
        session.ended_at = timezone.now()
        session.save(update_fields=["ended_at", "updated_at"])
        if session.mode == MODE_REPAIR and not session.is_paused:
            from apps.capsules.models import CONDITION_AFTER_CONFLICT
            from apps.capsules.services import mark_condition_met

            for owner in session.clubroom.memberships.filter(
                revoked_at__isnull=True, role=OWNER
            ).select_related("user"):
                mark_condition_met(
                    clubroom=session.clubroom,
                    user=owner.user,
                    condition_type=CONDITION_AFTER_CONFLICT,
                )
        _announce_feed_chat(
            clubroom=session.clubroom,
            event_type=EVENT_TALK_ENDED,
            actor=user,
            recipient_ids=_session_recipient_ids(session),
            link_path=reverse("deep_talk:session", kwargs={"pk": session.pk}),
            chat_notice="Ein Deep Talk wurde beendet.",
            chat_link_label="Zur Session",
            target_type="deep_talk.session",
            target_id=session.pk,
        )
    return session


def decline_session(*, session: TalkSession, user) -> TalkSession:
    membership = _require_session_access(session, user)
    if membership.role != OWNER:
        raise ValidationError("Nur Hauptmitglieder können die Session ablehnen.")
    if session.started_by_id == user.id:
        raise ValidationError("Du hast die Session gestartet.")
    return end_session(session=session, user=user)


def add_note(*, session: TalkSession, user, text: str) -> TalkNote:
    _require_session_access(session, user)
    if not session.is_active or session.is_paused:
        raise ValidationError("Notizen sind nur in einer aktiven Sitzung möglich.")
    text = text.strip()
    if len(text) < 2:
        raise ValidationError("Bitte schreib mindestens zwei Zeichen.")
    if len(text) > 500:
        raise ValidationError("Notizen dürfen höchstens 500 Zeichen lang sein.")
    return TalkNote.objects.create(session=session, author=user, text=text)


def update_note(*, note: TalkNote, user, text: str) -> TalkNote:
    session = note.session
    _require_session_access(session, user)
    if note.author_id != user.id:
        raise ValidationError("Du kannst nur eigene Notizen bearbeiten.")
    if not session.is_active or session.is_paused:
        raise ValidationError("Notizen sind nur in einer aktiven Sitzung bearbeitbar.")
    text = text.strip()
    if len(text) < 2:
        raise ValidationError("Bitte schreib mindestens zwei Zeichen.")
    if len(text) > 500:
        raise ValidationError("Notizen dürfen höchstens 500 Zeichen lang sein.")
    note.text = text
    note.save(update_fields=["text", "updated_at"])
    return note


def delete_note(*, note: TalkNote, user) -> TalkNote:
    session = note.session
    _require_session_access(session, user)
    if note.author_id != user.id:
        raise ValidationError("Du kannst nur eigene Notizen löschen.")
    if not session.is_active or session.is_paused:
        raise ValidationError("Notizen sind nur in einer aktiven Sitzung löschbar.")
    note.deleted_at = timezone.now()
    note.save(update_fields=["deleted_at", "updated_at"])
    return note


def crisis_access(clubroom, user) -> Membership:
    return _membership(clubroom, user, module="lounge")
