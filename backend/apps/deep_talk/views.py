from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.clubroom.models import Membership
from apps.clubroom.permissions import OWNER
from apps.core.live import fingerprint, is_htmx, live_response
from apps.deep_talk.forms import StartTalkForm, TalkInvitationForm
from apps.deep_talk.models import (
    INVITATION_ACCEPTED,
    INVITATION_OPENED,
    INVITATION_PROPOSED,
    MODE_REPAIR,
    MODE_TALK,
    TalkInvitation,
    TalkNote,
    TalkParticipant,
    TalkSession,
)
from apps.deep_talk.services import (
    accept_invitation,
    active_session,
    add_note,
    can_view_invitation,
    can_view_session,
    cancel_invitation,
    decline_invitation,
    decline_session,
    delete_note,
    end_session,
    expire_waiting_sessions,
    open_invitation,
    pause_session,
    plan_invitation,
    resume_session,
    session_presence,
    start_spontaneous,
    toggle_prompt,
    touch_participant,
    update_note,
    visible_invitations,
    visible_sessions,
)


def _membership_or_denied(request) -> Membership:
    membership = (
        Membership.objects.filter(
            user=request.user,
            revoked_at__isnull=True,
            clubroom__deleted_at__isnull=True,
        )
        .select_related("clubroom")
        .first()
    )
    if membership is None or not membership.has_module_access("deep_talk"):
        raise PermissionDenied("Kein Zugriff auf Deep Talk.")
    return membership


def _index_context(request, membership):
    clubroom = membership.clubroom
    expire_waiting_sessions(clubroom)
    invitations_queryset = visible_invitations(clubroom, request.user).filter(
        status__in=[INVITATION_PROPOSED, INVITATION_ACCEPTED]
    )
    sessions_queryset = visible_sessions(clubroom, request.user).filter(ended_at__isnull=True)
    sessions = list(sessions_queryset)
    for session in sessions:
        session.presence = session_presence(session)
        participant = next(
            (item for item in session.presence["participants"] if item.user_id == request.user.pk),
            None,
        )
        session.current_participant = participant
        missing = session.presence["missing_owners"]
        if participant is not None and participant.joined_at is None:
            session.waiting_label = "Wartet auf dich"
        elif missing:
            session.waiting_label = "Wartet auf " + ", ".join(
                item.user.display_label for item in missing
            )
        else:
            session.waiting_label = "Wartet"
    waiting_sessions = [session for session in sessions if session.presence["waiting"]]
    active_sessions = [session for session in sessions if not session.presence["waiting"]]
    history_sessions = list(
        visible_sessions(clubroom, request.user).filter(ended_at__isnull=False)[:10]
    )
    participants_queryset = TalkParticipant.objects.filter(session__in=sessions_queryset)
    is_owner = membership.role == OWNER
    version = fingerprint(
        invitations_queryset,
        sessions_queryset,
        participants_queryset,
        extra=f"clubroom:{clubroom.pk}:user:{request.user.pk}:{is_owner}",
    )
    return {
        "clubroom": clubroom,
        "membership": membership,
        "is_owner": is_owner,
        "invitations": list(invitations_queryset.prefetch_related("accompanists")),
        "waiting_sessions": waiting_sessions,
        "active_sessions": active_sessions,
        "history_sessions": history_sessions,
        "plan_form": TalkInvitationForm(clubroom=clubroom, auto_id="id_plan_%s"),
        "start_form": StartTalkForm(clubroom=clubroom, auto_id="id_start_%s"),
        "live_version": version,
    }


def index(request):
    membership = _membership_or_denied(request)
    return render(request, "deep_talk/index.html", _index_context(request, membership))


@login_required
def index_live(request):
    membership = _membership_or_denied(request)
    context = _index_context(request, membership)
    return live_response(
        request,
        template="deep_talk/_index_live.html",
        context=context,
        version=context["live_version"],
    )


@login_required
@require_POST
def plan(request):
    membership = _membership_or_denied(request)
    form = TalkInvitationForm(request.POST, clubroom=membership.clubroom, auto_id="id_plan_%s")
    if form.is_valid():
        try:
            invitation = plan_invitation(
                clubroom=membership.clubroom,
                user=request.user,
                mode=form.cleaned_data["mode"],
                scheduled_for=form.cleaned_data["scheduled_for"],
                note=form.cleaned_data["note"],
                accompanist_ids=[user.pk for user in form.cleaned_data["accompanists"]],
            )
        except ValidationError as exc:
            for message in exc.messages:
                messages.error(request, message)
        else:
            messages.success(request, "Deep Talk geplant.")
            return redirect("deep_talk:invitation", pk=invitation.pk)
    else:
        for errors in form.errors.values():
            for error in errors:
                messages.error(request, error)
    context = _index_context(request, membership)
    context["plan_form"] = form
    return render(request, "deep_talk/index.html", context)


@login_required
@require_POST
def start(request, mode):
    membership = _membership_or_denied(request)
    try:
        session = start_spontaneous(clubroom=membership.clubroom, user=request.user, mode=mode)
    except IntegrityError:
        session = active_session(membership.clubroom, mode)
        if session is None:
            messages.error(request, "Die Session konnte nicht gestartet werden.")
            return redirect("deep_talk:index")
        touch_participant(session, request.user)
    except ValidationError as exc:
        for message in exc.messages:
            messages.error(request, message)
        return redirect("deep_talk:index")
    return redirect("deep_talk:session", pk=session.pk)


@login_required
@require_POST
def start_with_accompanists(request):
    membership = _membership_or_denied(request)
    form = StartTalkForm(request.POST, clubroom=membership.clubroom, auto_id="id_start_%s")
    if form.is_valid():
        try:
            session = start_spontaneous(
                clubroom=membership.clubroom,
                user=request.user,
                mode=form.cleaned_data["mode"],
                accompanist_ids=[user.pk for user in form.cleaned_data["accompanists"]],
            )
        except IntegrityError:
            session = active_session(membership.clubroom, form.cleaned_data["mode"])
            if session is not None:
                touch_participant(session, request.user)
                return redirect("deep_talk:session", pk=session.pk)
            messages.error(request, "Die Session konnte nicht gestartet werden.")
        except ValidationError as exc:
            for message in exc.messages:
                messages.error(request, message)
        else:
            return redirect("deep_talk:session", pk=session.pk)
    else:
        for errors in form.errors.values():
            for error in errors:
                messages.error(request, error)
    context = _index_context(request, membership)
    context["start_form"] = form
    return render(request, "deep_talk/index.html", context)


def _invitation_context(request, membership, invitation):
    session = invitation.session
    version = fingerprint(
        TalkInvitation.objects.filter(pk=invitation.pk),
        TalkSession.objects.filter(pk=session.pk) if session else TalkSession.objects.none(),
        extra=f"user:{request.user.pk}",
    )
    return {
        "clubroom": membership.clubroom,
        "membership": membership,
        "invitation": invitation,
        "session": session,
        "accompanists": invitation.accompanists.all(),
        "is_owner": membership.role == OWNER,
        "is_accompanist": invitation.accompanists.filter(pk=request.user.pk).exists(),
        "can_accept": (
            membership.role == OWNER
            and invitation.status == INVITATION_PROPOSED
            and invitation.proposed_by_id != request.user.id
        ),
        "can_cancel": (
            membership.role == OWNER
            and invitation.proposed_by_id == request.user.id
            and invitation.status in {INVITATION_PROPOSED, INVITATION_ACCEPTED}
            and invitation.session_id is None
        ),
        "can_open": invitation.status in {INVITATION_ACCEPTED, INVITATION_OPENED},
        "live_version": version,
    }


@login_required
def invitation_detail(request, pk):
    membership = _membership_or_denied(request)
    invitation = get_object_or_404(
        TalkInvitation.objects.select_related(
            "proposed_by", "responded_by", "session", "calendar_entry"
        ).prefetch_related("accompanists"),
        pk=pk,
        clubroom=membership.clubroom,
    )
    if not can_view_invitation(invitation, request.user):
        raise PermissionDenied("Kein Zugriff auf diese Einladung.")
    return render(
        request,
        "deep_talk/invitation.html",
        _invitation_context(request, membership, invitation),
    )


@login_required
def invitation_live(request, pk):
    membership = _membership_or_denied(request)
    invitation = get_object_or_404(
        TalkInvitation.objects.select_related(
            "proposed_by", "responded_by", "session", "calendar_entry"
        ).prefetch_related("accompanists"),
        pk=pk,
        clubroom=membership.clubroom,
    )
    if not can_view_invitation(invitation, request.user):
        raise PermissionDenied("Kein Zugriff auf diese Einladung.")
    context = _invitation_context(request, membership, invitation)
    return live_response(
        request,
        template="deep_talk/_invitation_live.html",
        context=context,
        version=context["live_version"],
    )


@login_required
@require_POST
def respond_invitation(request, pk):
    membership = _membership_or_denied(request)
    invitation = get_object_or_404(TalkInvitation, pk=pk, clubroom=membership.clubroom)
    if not can_view_invitation(invitation, request.user):
        raise PermissionDenied("Kein Zugriff auf diese Einladung.")
    action = request.POST.get("action")
    try:
        if action == "accept":
            accept_invitation(invitation=invitation, user=request.user)
            messages.success(request, "Deep Talk angenommen.")
        elif action == "decline":
            decline_invitation(invitation=invitation, user=request.user)
            messages.success(request, "Deep Talk abgelehnt.")
        else:
            raise ValidationError("Unbekannte Aktion.")
    except ValidationError as exc:
        for message in exc.messages:
            messages.error(request, message)
    return redirect("deep_talk:invitation", pk=invitation.pk)


@login_required
@require_POST
def cancel_invitation_view(request, pk):
    membership = _membership_or_denied(request)
    invitation = get_object_or_404(TalkInvitation, pk=pk, clubroom=membership.clubroom)
    try:
        cancel_invitation(invitation=invitation, user=request.user)
    except ValidationError as exc:
        for message in exc.messages:
            messages.error(request, message)
        return redirect("deep_talk:invitation", pk=invitation.pk)
    messages.success(request, "Einladung abgesagt.")
    return redirect("deep_talk:index")


@login_required
@require_POST
def open_invitation_view(request, pk):
    membership = _membership_or_denied(request)
    invitation = get_object_or_404(TalkInvitation, pk=pk, clubroom=membership.clubroom)
    try:
        session = open_invitation(invitation=invitation, user=request.user)
    except IntegrityError:
        session = invitation.session or active_session(invitation.clubroom, invitation.mode)
        if session is None:
            messages.error(request, "Die Session konnte nicht geöffnet werden.")
            return redirect("deep_talk:invitation", pk=invitation.pk)
        touch_participant(session, request.user)
    except ValidationError as exc:
        for message in exc.messages:
            messages.error(request, message)
        return redirect("deep_talk:invitation", pk=invitation.pk)
    return redirect("deep_talk:session", pk=session.pk)


def _session_context(request, membership, session):
    presence = session_presence(session)
    invitation = (
        session.invitations.select_related("proposed_by").prefetch_related("accompanists").first()
    )
    current_participant = session.participants.filter(user=request.user).first()
    return {
        "clubroom": membership.clubroom,
        "membership": membership,
        "session": session,
        "prompts": list(session.prompts.all()),
        "notes": list(session.notes.filter(deleted_at__isnull=True).select_related("author")),
        "is_active": session.is_active,
        "can_write_notes": session.is_active and not session.is_paused,
        "presence": presence,
        "participants": presence["participants"],
        "invitation": invitation,
        "current_participant": current_participant,
    }


def _state_version(session):
    return fingerprint(
        TalkSession.objects.filter(pk=session.pk),
        TalkParticipant.objects.filter(session=session),
    )


def _content_version(session):
    prompts = session.prompts.all()
    notes = session.notes.filter(deleted_at__isnull=True)
    return fingerprint(
        TalkSession.objects.filter(pk=session.pk),
        prompts,
        notes,
        extra=f"answered:{prompts.filter(answered=True).count()}",
    )


@login_required
def session_detail(request, pk):
    membership = _membership_or_denied(request)
    session = get_object_or_404(
        TalkSession.objects.select_related("clubroom", "started_by", "timeout_by"),
        pk=pk,
        clubroom=membership.clubroom,
        mode__in=[MODE_TALK, MODE_REPAIR],
    )
    if not can_view_session(session, request.user):
        raise PermissionDenied("Kein Zugriff auf diese Sitzung.")
    if session.is_active:
        touch_participant(session, request.user)
    context = _session_context(request, membership, session)
    context["state_live_version"] = _state_version(session)
    context["content_live_version"] = _content_version(session)
    return render(request, "deep_talk/session.html", context)


@login_required
def session_state_live(request, pk):
    membership = _membership_or_denied(request)
    session = get_object_or_404(
        TalkSession.objects.select_related("clubroom", "started_by", "timeout_by"),
        pk=pk,
        clubroom=membership.clubroom,
        mode__in=[MODE_TALK, MODE_REPAIR],
    )
    if not can_view_session(session, request.user):
        raise PermissionDenied("Kein Zugriff auf diese Sitzung.")
    if session.is_active:
        touch_participant(session, request.user)
    return live_response(
        request,
        template="deep_talk/_state_live.html",
        context=_session_context(request, membership, session),
        version=_state_version(session),
    )


@login_required
def session_content_live(request, pk):
    membership = _membership_or_denied(request)
    session = get_object_or_404(
        TalkSession.objects.select_related("clubroom", "started_by", "timeout_by"),
        pk=pk,
        clubroom=membership.clubroom,
        mode__in=[MODE_TALK, MODE_REPAIR],
    )
    if not can_view_session(session, request.user):
        raise PermissionDenied("Kein Zugriff auf diese Sitzung.")
    return live_response(
        request,
        template="deep_talk/_content_live.html",
        context=_session_context(request, membership, session),
        version=_content_version(session),
    )


@login_required
@require_POST
def toggle_prompt_view(request, pk, prompt_id):
    membership = _membership_or_denied(request)
    session = get_object_or_404(
        TalkSession, pk=pk, clubroom=membership.clubroom, mode__in=[MODE_TALK, MODE_REPAIR]
    )
    try:
        toggle_prompt(session=session, prompt_id=prompt_id, user=request.user)
    except ValidationError as exc:
        for message in exc.messages:
            messages.error(request, message)
    if is_htmx(request):
        session.refresh_from_db()
        return render(
            request,
            "deep_talk/_prompts_response.html",
            _session_context(request, membership, session),
        )
    return redirect("deep_talk:session", pk=session.pk)


@login_required
@require_POST
def timeout(request, pk):
    membership = _membership_or_denied(request)
    session = get_object_or_404(TalkSession, pk=pk, clubroom=membership.clubroom)
    try:
        pause_session(session=session, user=request.user)
    except ValidationError as exc:
        for message in exc.messages:
            messages.error(request, message)
    else:
        messages.success(request, "Time-out. Pause ohne Begründung.")
    if is_htmx(request):
        session.refresh_from_db()
        return render(
            request,
            "deep_talk/_state_response.html",
            _session_context(request, membership, session),
        )
    return redirect("deep_talk:session", pk=session.pk)


@login_required
@require_POST
def resume(request, pk):
    membership = _membership_or_denied(request)
    session = get_object_or_404(TalkSession, pk=pk, clubroom=membership.clubroom)
    try:
        resume_session(session=session, user=request.user)
    except ValidationError as exc:
        for message in exc.messages:
            messages.error(request, message)
    else:
        messages.success(request, "Weiter im Gespräch.")
    if is_htmx(request):
        session.refresh_from_db()
        return render(
            request,
            "deep_talk/_state_response.html",
            _session_context(request, membership, session),
        )
    return redirect("deep_talk:session", pk=session.pk)


@login_required
@require_POST
def end(request, pk):
    membership = _membership_or_denied(request)
    session = get_object_or_404(TalkSession, pk=pk, clubroom=membership.clubroom)
    try:
        end_session(session=session, user=request.user)
    except ValidationError as exc:
        for message in exc.messages:
            messages.error(request, message)
    else:
        messages.success(request, "Sitzung beendet.")
    return redirect("deep_talk:index")


@login_required
@require_POST
def decline_session_view(request, pk):
    membership = _membership_or_denied(request)
    session = get_object_or_404(TalkSession, pk=pk, clubroom=membership.clubroom)
    try:
        decline_session(session=session, user=request.user)
    except ValidationError as exc:
        for message in exc.messages:
            messages.error(request, message)
    else:
        messages.success(request, "Sitzung abgelehnt.")
    return redirect("deep_talk:index")


@login_required
@require_POST
def add_note_view(request, pk):
    membership = _membership_or_denied(request)
    session = get_object_or_404(
        TalkSession, pk=pk, clubroom=membership.clubroom, mode__in=[MODE_TALK, MODE_REPAIR]
    )
    try:
        add_note(session=session, user=request.user, text=request.POST.get("text", ""))
    except ValidationError as exc:
        for message in exc.messages:
            messages.error(request, message)
    else:
        messages.success(request, "Notiz gespeichert.")
    if is_htmx(request):
        session.refresh_from_db()
        return render(
            request,
            "deep_talk/_notes_response.html",
            _session_context(request, membership, session),
        )
    return redirect("deep_talk:session", pk=session.pk)


@login_required
@require_POST
def update_note_view(request, pk, note_id):
    membership = _membership_or_denied(request)
    note = get_object_or_404(
        TalkNote,
        pk=note_id,
        session__pk=pk,
        session__clubroom=membership.clubroom,
        deleted_at__isnull=True,
    )
    try:
        update_note(note=note, user=request.user, text=request.POST.get("text", ""))
    except ValidationError as exc:
        for message in exc.messages:
            messages.error(request, message)
    else:
        messages.success(request, "Notiz aktualisiert.")
    if is_htmx(request):
        session = get_object_or_404(TalkSession, pk=pk, clubroom=membership.clubroom)
        return render(
            request,
            "deep_talk/_notes_response.html",
            _session_context(request, membership, session),
        )
    return redirect("deep_talk:session", pk=pk)


@login_required
@require_POST
def delete_note_view(request, pk, note_id):
    membership = _membership_or_denied(request)
    note = get_object_or_404(
        TalkNote,
        pk=note_id,
        session__pk=pk,
        session__clubroom=membership.clubroom,
        deleted_at__isnull=True,
    )
    try:
        delete_note(note=note, user=request.user)
    except ValidationError as exc:
        for message in exc.messages:
            messages.error(request, message)
    else:
        messages.success(request, "Notiz gelöscht.")
    if is_htmx(request):
        session = get_object_or_404(TalkSession, pk=pk, clubroom=membership.clubroom)
        return render(
            request,
            "deep_talk/_notes_response.html",
            _session_context(request, membership, session),
        )
    return redirect("deep_talk:session", pk=pk)
