from datetime import timedelta

import pytest
from django.core.exceptions import ValidationError
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import User
from apps.calendar.models import CATEGORY_TALK, CalendarEntry
from apps.clubroom.models import Membership
from apps.clubroom.permissions import ADVISOR, MEDIATOR, OWNER
from apps.clubroom.services import create_clubroom
from apps.deep_talk.models import (
    INVITATION_ACCEPTED,
    INVITATION_OPENED,
    INVITATION_PROPOSED,
    MODE_TALK,
    TalkParticipant,
)
from apps.deep_talk.services import (
    accept_invitation,
    cancel_invitation,
    decline_invitation,
    decline_session,
    open_invitation,
    plan_invitation,
    session_presence,
    start_spontaneous,
)
from apps.feed.models import (
    EVENT_TALK_ACCEPTED,
    EVENT_TALK_CANCELLED,
    EVENT_TALK_DECLINED,
    EVENT_TALK_ENDED,
    EVENT_TALK_INVITED,
    EVENT_TALK_STARTED,
    FeedEvent,
    Notification,
)
from apps.messaging.models import KIND_SYSTEM, Message

pytestmark = pytest.mark.django_db


def make_room():
    anna = User.objects.create_user(
        username="anna", email="anna@example.com", password="sehr-geheim-1234"
    )
    bea = User.objects.create_user(
        username="bea", email="bea@example.com", password="sehr-geheim-1234"
    )
    advisor = User.objects.create_user(
        username="beratung", email="beratung@example.com", password="sehr-geheim-1234"
    )
    mediator = User.objects.create_user(
        username="mediation", email="mediation@example.com", password="sehr-geheim-1234"
    )
    clubroom = create_clubroom(user=anna, name="Unser Raum", safe_word="Anker")
    Membership.objects.create(clubroom=clubroom, user=bea, role=OWNER)
    Membership.objects.create(clubroom=clubroom, user=advisor, role=ADVISOR)
    Membership.objects.create(clubroom=clubroom, user=mediator, role=MEDIATOR)
    return clubroom, anna, bea, advisor, mediator


def future(hours=2):
    return timezone.now() + timedelta(hours=hours)


def test_plan_accept_and_open_uses_same_session():
    clubroom, anna, bea, advisor, _mediator = make_room()
    invitation = plan_invitation(
        clubroom=clubroom,
        user=anna,
        mode=MODE_TALK,
        scheduled_for=future(),
        note="Bitte ohne Handy.",
        accompanist_ids=[advisor.pk],
    )

    assert invitation.status == INVITATION_PROPOSED
    assert list(invitation.accompanists.all()) == [advisor]
    assert Notification.objects.filter(user=bea, event_type=EVENT_TALK_INVITED).exists()
    assert Notification.objects.filter(user=advisor, event_type=EVENT_TALK_INVITED).exists()
    assert FeedEvent.objects.filter(event_type=EVENT_TALK_INVITED).exists()
    invitation_path = reverse("deep_talk:invitation", kwargs={"pk": invitation.pk})
    assert Message.objects.filter(
        clubroom=clubroom,
        kind=KIND_SYSTEM,
        link_path=invitation_path,
    ).exists()

    accept_invitation(invitation=invitation, user=bea)
    invitation.refresh_from_db()
    assert invitation.status == INVITATION_ACCEPTED
    assert invitation.calendar_entry is not None
    assert invitation.calendar_entry.category == CATEGORY_TALK
    assert invitation.calendar_entry.title == "Deep Talk"
    assert Notification.objects.filter(user=anna, event_type=EVENT_TALK_ACCEPTED).exists()
    assert not FeedEvent.objects.filter(event_type=EVENT_TALK_ACCEPTED).exists()

    session = open_invitation(invitation=invitation, user=bea)
    invitation.refresh_from_db()
    assert invitation.status == INVITATION_OPENED
    assert invitation.session_id == session.pk
    assert TalkParticipant.objects.filter(
        session=session, user=bea, joined_at__isnull=False
    ).exists()
    assert TalkParticipant.objects.filter(
        session=session, user=anna, joined_at__isnull=True
    ).exists()
    assert TalkParticipant.objects.filter(
        session=session, user=advisor, joined_at__isnull=True
    ).exists()
    assert FeedEvent.objects.filter(event_type=EVENT_TALK_STARTED).count() == 1

    same_session = open_invitation(invitation=invitation, user=anna)
    assert same_session.pk == session.pk
    assert TalkParticipant.objects.filter(
        session=session, user=anna, joined_at__isnull=False
    ).exists()
    assert FeedEvent.objects.filter(event_type=EVENT_TALK_STARTED).count() == 1
    presence = session_presence(session)
    assert presence["owners_joined"] is True


def test_spontaneous_start_notifies_partner_and_accompanist():
    clubroom, anna, bea, advisor, _mediator = make_room()
    session = start_spontaneous(
        clubroom=clubroom,
        user=anna,
        mode=MODE_TALK,
        accompanist_ids=[advisor.pk],
    )
    assert TalkParticipant.objects.filter(session=session, user=bea).exists()
    assert TalkParticipant.objects.filter(session=session, user=advisor).exists()
    assert Notification.objects.filter(user=bea, event_type=EVENT_TALK_STARTED).exists()
    assert Notification.objects.filter(user=advisor, event_type=EVENT_TALK_STARTED).exists()
    assert FeedEvent.objects.filter(event_type=EVENT_TALK_STARTED).exists()


def test_decline_invitation_notifies_proposer_and_removes_nothing():
    clubroom, anna, bea, advisor, _mediator = make_room()
    invitation = plan_invitation(
        clubroom=clubroom,
        user=anna,
        mode=MODE_TALK,
        scheduled_for=future(),
        accompanist_ids=[advisor.pk],
    )
    decline_invitation(invitation=invitation, user=bea)
    invitation.refresh_from_db()
    assert invitation.status == "declined"
    assert invitation.calendar_entry is None
    assert Notification.objects.filter(user=anna, event_type=EVENT_TALK_DECLINED).exists()
    assert not FeedEvent.objects.filter(event_type=EVENT_TALK_DECLINED).exists()


def test_cancel_accepted_invitation_deletes_calendar_and_notifies():
    clubroom, anna, bea, _advisor, _mediator = make_room()
    invitation = plan_invitation(
        clubroom=clubroom,
        user=anna,
        mode=MODE_TALK,
        scheduled_for=future(),
    )
    accept_invitation(invitation=invitation, user=bea)
    invitation.refresh_from_db()
    calendar_id = invitation.calendar_entry_id
    cancel_invitation(invitation=invitation, user=anna)
    invitation.refresh_from_db()
    assert invitation.status == "cancelled"
    assert not CalendarEntry.objects.filter(pk=calendar_id).exists()
    assert Notification.objects.filter(user=bea, event_type=EVENT_TALK_CANCELLED).exists()


def test_unique_open_invitation_per_mode():
    clubroom, anna, _bea, _advisor, _mediator = make_room()
    plan_invitation(
        clubroom=clubroom,
        user=anna,
        mode=MODE_TALK,
        scheduled_for=future(),
    )
    with pytest.raises(ValidationError):
        plan_invitation(
            clubroom=clubroom,
            user=anna,
            mode=MODE_TALK,
            scheduled_for=future(3),
        )


def test_accompanist_sees_only_invited_invitation_and_session(client):
    clubroom, anna, bea, advisor, mediator = make_room()
    invitation = plan_invitation(
        clubroom=clubroom,
        user=anna,
        mode=MODE_TALK,
        scheduled_for=future(),
        accompanist_ids=[advisor.pk],
    )
    accept_invitation(invitation=invitation, user=bea)
    session = open_invitation(invitation=invitation, user=bea)

    client.force_login(advisor)
    assert client.get(reverse("deep_talk:index")).status_code == 200
    assert (
        client.get(reverse("deep_talk:invitation", kwargs={"pk": invitation.pk})).status_code == 200
    )
    assert client.get(reverse("deep_talk:session", kwargs={"pk": session.pk})).status_code == 200

    client.force_login(mediator)
    assert (
        client.get(reverse("deep_talk:invitation", kwargs={"pk": invitation.pk})).status_code == 403
    )
    assert client.get(reverse("deep_talk:session", kwargs={"pk": session.pk})).status_code == 403


def test_safe_mode_queues_notification_and_suppresses_feed_chat():
    clubroom, anna, bea, _advisor, _mediator = make_room()
    bea.is_safe_mode_active = True
    bea.save(update_fields=["is_safe_mode_active"])

    invitation = plan_invitation(
        clubroom=clubroom,
        user=anna,
        mode=MODE_TALK,
        scheduled_for=future(),
    )

    notification = Notification.objects.get(user=bea, event_type=EVENT_TALK_INVITED)
    assert notification.delivered_at is None
    assert not FeedEvent.objects.filter(event_type=EVENT_TALK_INVITED).exists()
    assert not Message.objects.filter(clubroom=clubroom, kind=KIND_SYSTEM).exists()
    assert invitation.status == INVITATION_PROPOSED


def test_index_offers_decline_only_to_non_starter(client):
    clubroom, anna, bea, _advisor, _mediator = make_room()
    start_spontaneous(clubroom=clubroom, user=anna, mode=MODE_TALK)

    client.force_login(bea)
    assert "Nicht jetzt" in client.get(reverse("deep_talk:index")).content.decode()
    client.force_login(anna)
    assert "Nicht jetzt" not in client.get(reverse("deep_talk:index")).content.decode()


def test_decline_waiting_session_ends_and_notifies():
    clubroom, anna, bea, _advisor, _mediator = make_room()
    session = start_spontaneous(clubroom=clubroom, user=anna, mode=MODE_TALK)
    decline_session(session=session, user=bea)
    session.refresh_from_db()
    assert session.ended_at is not None
    assert Notification.objects.filter(user=anna, event_type=EVENT_TALK_ENDED).exists()


def test_header_live_shows_talk_invitation_with_deep_link(client):
    clubroom, anna, bea, _advisor, _mediator = make_room()
    invitation = plan_invitation(
        clubroom=clubroom,
        user=anna,
        mode=MODE_TALK,
        scheduled_for=future(),
    )
    client.force_login(bea)
    response = client.get(reverse("core:header_live"))
    html = response.content.decode()
    assert "Deep Talk geplant" in html
    assert reverse("deep_talk:invitation", kwargs={"pk": invitation.pk}) in html


def test_live_index_and_invitation_endpoints(client):
    clubroom, anna, bea, _advisor, _mediator = make_room()
    invitation = plan_invitation(
        clubroom=clubroom,
        user=anna,
        mode=MODE_TALK,
        scheduled_for=future(),
    )
    client.force_login(bea)
    index_html = client.get(reverse("deep_talk:index")).content.decode()
    assert 'id="id_plan_mode"' in index_html
    assert 'id="id_start_mode"' in index_html
    assert 'id="id_mode"' not in index_html
    assert "Deep Talk planen" in index_html
    assert "Termin wählen" in index_html
    assert "Begleitung (optional)" in index_html
    assert "Mit Begleitung starten" in index_html
    assert 'id="id_plan_accompanists_0"' in index_html
    assert 'type="checkbox"' in index_html
    response = client.get(reverse("deep_talk:index_live"))
    assert response.status_code == 200
    version = response.context["live_version"]
    assert client.get(reverse("deep_talk:index_live"), {"v": version}).status_code == 204

    invitation_response = client.get(
        reverse("deep_talk:invitation_live", kwargs={"pk": invitation.pk})
    )
    assert invitation_response.status_code == 200
    invitation_version = invitation_response.context["live_version"]
    assert (
        client.get(
            reverse("deep_talk:invitation_live", kwargs={"pk": invitation.pk}),
            {"v": invitation_version},
        ).status_code
        == 204
    )
