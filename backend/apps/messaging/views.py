from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.clubroom.models import Membership
from apps.clubroom.permissions import OWNER
from apps.core.live import fingerprint, is_htmx, live_response
from apps.feed.models import EVENT_MESSAGE_CREATED, Notification
from apps.feed.notices import link_for_event
from apps.feed.services import record_event
from apps.messaging.forms import MessageForm
from apps.messaging.models import KIND_QUICK, KIND_TEXT, QUICK_MESSAGES, Message


def _membership_or_denied(request):
    membership = (
        Membership.objects.filter(
            user=request.user,
            revoked_at__isnull=True,
            clubroom__deleted_at__isnull=True,
        )
        .select_related("clubroom")
        .first()
    )
    if (
        membership is None
        or membership.role != OWNER
        or not membership.has_module_access("messages")
    ):
        raise PermissionDenied("Kein Zugriff auf Nachrichten.")
    return membership


def _message_queryset(clubroom):
    return Message.objects.filter(clubroom=clubroom, deleted_at__isnull=True).select_related(
        "sender"
    )


def _news_queryset(user):
    return Notification.objects.filter(
        user=user, delivered_at__isnull=False, inapp_suppressed=False
    ).exclude(event_type=EVENT_MESSAGE_CREATED)


def _build_context(request, membership, form=None):
    clubroom = membership.clubroom
    Message.objects.filter(clubroom=clubroom, deleted_at__isnull=True).exclude(
        sender=request.user
    ).filter(read_at__isnull=True).update(read_at=timezone.now(), updated_at=timezone.now())
    message_queryset = _message_queryset(clubroom)
    news_queryset = _news_queryset(request.user)
    version = fingerprint(
        message_queryset,
        news_queryset,
        extra=f"user:{request.user.pk}",
    )
    other_owners = list(clubroom.active_memberships().filter(role=OWNER).exclude(user=request.user))
    partner = other_owners[0] if len(other_owners) == 1 else None
    news = []
    for notification in news_queryset.order_by("-created_at", "-id")[:5]:
        news.append(
            {
                "id": notification.pk,
                "event_type": notification.event_type,
                "label": notification.get_event_type_display(),
                "path": notification.link_path or link_for_event(notification.event_type),
                "created_at": notification.created_at,
            }
        )
    return (
        {
            "clubroom": clubroom,
            "membership": membership,
            "messages_list": message_queryset[:200],
            "form": form or MessageForm(),
            "quick_messages": QUICK_MESSAGES,
            "partner": partner,
            "news": news,
            "live_version": version,
        },
        version,
    )


def index(request):
    membership = _membership_or_denied(request)
    form = MessageForm()
    if request.method == "POST":
        form = MessageForm(request.POST)
        if form.is_valid():
            Message.objects.create(
                clubroom=membership.clubroom,
                sender=request.user,
                body=form.cleaned_data["body"],
                kind=KIND_TEXT,
            )
            record_event(
                clubroom=membership.clubroom,
                event_type=EVENT_MESSAGE_CREATED,
                actor=request.user,
                target_type="messaging.message",
                target_id="thread",
            )
            messages.success(request, "Nachricht gesendet.")
            if is_htmx(request):
                context, _version = _build_context(request, membership)
                return render(request, "messaging/_thread_response.html", context)
            return redirect("messaging:index")
        messages.error(request, "Bitte eine Nachricht eingeben.")
        if is_htmx(request):
            context, _version = _build_context(request, membership, form=form)
            return render(request, "messaging/_thread_response.html", context)
    context, _version = _build_context(request, membership, form=form)
    return render(request, "messaging/index.html", context)


@login_required
def live(request):
    membership = _membership_or_denied(request)
    context, version = _build_context(request, membership)
    return live_response(
        request,
        template="messaging/_live.html",
        context=context,
        version=version,
    )


@login_required
@require_POST
def send_quick(request):
    membership = _membership_or_denied(request)
    key = request.POST.get("quick_key", "")
    if key not in dict(QUICK_MESSAGES):
        messages.error(request, "Unbekanntes Kurzsignal.")
        if is_htmx(request):
            context, _version = _build_context(request, membership)
            return render(request, "messaging/_thread_response.html", context)
        return redirect("messaging:index")
    Message.objects.create(
        clubroom=membership.clubroom,
        sender=request.user,
        kind=KIND_QUICK,
        quick_key=key,
    )
    record_event(
        clubroom=membership.clubroom,
        event_type=EVENT_MESSAGE_CREATED,
        actor=request.user,
        target_type="messaging.message",
        target_id="thread",
    )
    if is_htmx(request):
        context, _version = _build_context(request, membership)
        return render(request, "messaging/_thread_response.html", context)
    return redirect("messaging:index")


@login_required
@require_POST
def delete_message(request, pk):
    membership = _membership_or_denied(request)
    message = get_object_or_404(
        Message,
        pk=pk,
        clubroom=membership.clubroom,
        sender=request.user,
        kind__in=[KIND_TEXT, KIND_QUICK],
    )
    message.deleted_at = timezone.now()
    message.body = ""
    message.save(update_fields=["deleted_at", "body", "updated_at"])
    if is_htmx(request):
        context, _version = _build_context(request, membership)
        return render(request, "messaging/_thread_response.html", context)
    return redirect("messaging:index")
