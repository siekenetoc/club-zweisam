from django.contrib.auth.hashers import make_password
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.admin_panel.models import BreakGlassRequest
from apps.capsules.models import CapsuleConditionOptIn, TimeCapsule
from apps.clubroom.models import Membership
from apps.core.audit import AuditEntry
from apps.deep_talk.models import TalkNote
from apps.feed.models import (
    Notification,
    NotificationSubscription,
    PersonalNotificationChannel,
)
from apps.gratitude.models import GratitudeEntry
from apps.lounge.models import CheckIn, WeeklyReviewOptIn
from apps.moments.models import DailyChoice
from apps.playbook.models import PlaybookOptIn, SecretMission
from apps.points.models import Ledger, Redemption
from apps.preferences.models import PreferenceAnswer
from apps.profiles.models import MemberProfile, OnboardingProgress, ProfileTrait
from apps.roulette.models import AnswerGuess, BlindModeOptIn, BlindReveal, DeckOptIn, SecretDeal
from apps.wishes.models import Wish, WishResponse


def export_user_data(user) -> dict:
    memberships = user.memberships.select_related("clubroom").all()
    wishes = Wish.objects.filter(created_by=user).select_related("clubroom")
    responses = WishResponse.objects.filter(responded_by=user).select_related("wish")
    check_ins = CheckIn.objects.filter(user=user).select_related("clubroom")
    ledgers = Ledger.objects.filter(owner=user).prefetch_related("entries")
    redemptions = Redemption.objects.filter(requested_by=user).select_related("reward")
    accepted = Redemption.objects.filter(accepted_by=user).select_related("reward")
    notifications = Notification.objects.filter(user=user)
    audit = AuditEntry.objects.filter(actor=user)
    break_glass = BreakGlassRequest.objects.filter(requested_by=user)
    subscriptions = NotificationSubscription.objects.filter(user=user).select_related("channel")
    personal_channels = PersonalNotificationChannel.objects.filter(user=user)

    return {
        "account": {
            "username": user.username,
            "email": user.email,
            "first_name": user.first_name,
            "last_name": user.last_name,
            "date_joined": user.date_joined,
            "last_login": user.last_login,
            "age_verified": user.age_verified,
            "tos_accepted_at": user.tos_accepted_at,
            "shared_email_fallback": user.shared_email_fallback,
        },
        "memberships": [
            {
                "clubroom": membership.clubroom.name,
                "slug": membership.clubroom.slug,
                "role": membership.role,
                "accepted_at": membership.accepted_at,
                "revoked_at": membership.revoked_at,
            }
            for membership in memberships
        ],
        "wishes_created": [
            {
                "clubroom": wish.clubroom.name,
                "type": wish.type,
                "category": wish.category,
                "intensity": wish.intensity,
                "timeframe": wish.timeframe,
                "title": wish.title,
                "body": wish.body,
                "is_private": wish.is_private,
                "status": wish.status,
                "created_at": wish.created_at,
                "updated_at": wish.updated_at,
            }
            for wish in wishes
        ],
        "wish_responses": [
            {
                "wish_id": response.wish_id,
                "wish_type": response.wish.type,
                "action": response.action,
                "note": response.note,
                "created_at": response.created_at,
            }
            for response in responses
        ],
        "check_ins": [
            {
                "clubroom": check_in.clubroom.name,
                "date": check_in.date,
                "mood": check_in.mood,
                "energy": check_in.energy,
                "closeness": check_in.closeness,
            }
            for check_in in check_ins
        ],
        "ledgers": [
            {
                "clubroom": ledger.clubroom.name,
                "scope": ledger.scope,
                "balance": ledger.balance,
                "entries": [
                    {
                        "delta": entry.delta,
                        "reason": entry.reason,
                        "created_at": entry.created_at,
                    }
                    for entry in ledger.entries.all()
                ],
            }
            for ledger in ledgers
        ],
        "redemptions_requested": [
            {
                "reward": redemption.reward.title,
                "cost": redemption.reward.cost,
                "status": redemption.status,
                "created_at": redemption.created_at,
                "completed_at": redemption.completed_at,
            }
            for redemption in redemptions
        ],
        "redemptions_accepted": [
            {
                "reward": redemption.reward.title,
                "cost": redemption.reward.cost,
                "status": redemption.status,
            }
            for redemption in accepted
        ],
        "notifications": [
            {
                "event_type": notification.event_type,
                "created_at": notification.created_at,
                "delivered_at": notification.delivered_at,
            }
            for notification in notifications
        ],
        "audit_entries": [
            {
                "action": entry.action,
                "target_type": entry.target_type,
                "target_id": entry.target_id,
                "created_at": entry.created_at,
            }
            for entry in audit
        ],
        "push_subscriptions": [
            {
                "channel": subscription.channel.label,
                "provider": subscription.channel.provider,
                "destination": subscription.destination,
                "enabled": subscription.is_enabled,
            }
            for subscription in subscriptions
        ],
        "personal_push_channels": [
            {
                "provider": channel.provider,
                "label": channel.label,
                "enabled": channel.is_enabled,
            }
            for channel in personal_channels
        ],
        "preferences": [
            {
                "question": answer.question.text,
                "polarity": answer.polarity,
                "answer": answer.answer,
                "created_at": answer.created_at,
                "updated_at": answer.updated_at,
            }
            for answer in PreferenceAnswer.objects.filter(user=user).select_related("question")
        ],
        "member_profiles": [
            {
                "clubroom": profile.clubroom.name,
                "communication_need": profile.communication_need,
                "conflict_need": profile.conflict_need,
                "closeness_need": profile.closeness_need,
                "current_focus": profile.current_focus,
                "daily_rhythm": profile.daily_rhythm,
                "profile_released_at": profile.profile_released_at,
                "created_at": profile.created_at,
                "updated_at": profile.updated_at,
            }
            for profile in MemberProfile.objects.filter(user=user).select_related("clubroom")
        ],
        "profile_traits": [
            {
                "clubroom": trait.clubroom.name,
                "polarity": trait.polarity,
                "label": trait.label,
                "is_custom": trait.catalog_item_id is None,
                "created_at": trait.created_at,
            }
            for trait in ProfileTrait.objects.filter(user=user).select_related(
                "clubroom", "catalog_item"
            )
        ],
        "onboarding_progress": [
            {
                "clubroom": progress.clubroom.name,
                "mode": progress.mode,
                "completed_steps": progress.completed_steps,
                "started_at": progress.started_at,
                "completed_at": progress.completed_at,
            }
            for progress in OnboardingProgress.objects.filter(user=user).select_related("clubroom")
        ],
        "gratitudes": [
            {
                "text": entry.text,
                "created_at": entry.created_at,
                "updated_at": entry.updated_at,
            }
            for entry in GratitudeEntry.objects.filter(author=user)
        ],
        "talk_notes": [
            {
                "session": note.session_id,
                "text": note.text,
                "created_at": note.created_at,
            }
            for note in TalkNote.objects.filter(author=user)
        ],
        "time_capsules": [
            {
                "author": capsule.author.username,
                "recipient": capsule.recipient.username,
                "kind": capsule.kind,
                "content": capsule.content,
                "reason": capsule.reason,
                "unlock_at": capsule.unlock_at,
                "opened_at": capsule.opened_at,
                "revoked_at": capsule.revoked_at,
                "unlock_mode": capsule.unlock_mode,
                "condition_type": capsule.condition_type,
                "condition_threshold": capsule.condition_threshold,
                "condition_met_at": capsule.condition_met_at,
                "open_reason": capsule.open_reason,
            }
            for capsule in TimeCapsule.objects.filter(
                Q(author=user) | Q(recipient=user)
            ).select_related("author", "recipient")
        ],
        "daily_choices": [
            {
                "date": choice.date,
                "prompt": choice.prompt.text,
                "choice": choice.choice,
            }
            for choice in DailyChoice.objects.filter(user=user).select_related("prompt")
        ],
        "blind_mode_opt_ins": [
            {"clubroom": opt_in.clubroom_id, "created_at": opt_in.created_at}
            for opt_in in BlindModeOptIn.objects.filter(user=user)
        ],
        "blind_guesses": [
            {
                "round": guess.round_id,
                "question": guess.question_id,
                "guess": guess.guess,
                "created_at": guess.created_at,
            }
            for guess in AnswerGuess.objects.filter(guesser=user)
        ],
        "blind_reveals": [
            {
                "round": reveal.round_id,
                "question": reveal.question_id,
                "result": reveal.result,
                "revealed_at": reveal.revealed_at,
            }
            for reveal in BlindReveal.objects.filter(round__answers__user=user).distinct()
        ],
        "secret_missions": [
            {
                "created_by": mission.created_by.username,
                "assigned_to": mission.assigned_to.username,
                "text": mission.text,
                "status": mission.status,
                "created_at": mission.created_at,
            }
            for mission in SecretMission.objects.filter(
                Q(created_by=user) | Q(assigned_to=user)
            ).select_related("created_by", "assigned_to")
        ],
        "secret_deals": [
            {
                "round": deal.round_id,
                "status": deal.status,
                "created_at": deal.created_at,
                "expires_at": deal.expires_at,
            }
            for deal in SecretDeal.objects.filter(proposed_by=user)
        ],
        "break_glass_requests": [
            {
                "target_type": request.target_type,
                "target_id": request.target_id,
                "reason": request.reason,
                "created_at": request.created_at,
            }
            for request in break_glass
        ],
    }


@transaction.atomic
def delete_user_data(user) -> dict:
    user_id = user.pk
    now = timezone.now()

    Membership.objects.filter(user=user, revoked_at__isnull=True).update(
        revoked_at=now, updated_at=now
    )
    CheckIn.objects.filter(user=user).delete()
    WishResponse.objects.filter(responded_by=user).update(note="")
    Wish.objects.filter(created_by=user).update(title="Gelöschter Wunsch", body="", updated_at=now)
    Notification.objects.filter(user=user).delete()
    NotificationSubscription.objects.filter(user=user).delete()
    PersonalNotificationChannel.objects.filter(user=user).delete()
    PreferenceAnswer.objects.filter(user=user).delete()
    MemberProfile.objects.filter(user=user).delete()
    ProfileTrait.objects.filter(user=user).delete()
    OnboardingProgress.objects.filter(user=user).delete()
    TalkNote.objects.filter(author=user).delete()
    TimeCapsule.objects.filter(Q(author=user) | Q(recipient=user)).delete()
    CapsuleConditionOptIn.objects.filter(user=user).delete()
    DailyChoice.objects.filter(user=user).delete()
    SecretMission.objects.filter(Q(created_by=user) | Q(assigned_to=user)).delete()
    BlindModeOptIn.objects.filter(user=user).delete()
    AnswerGuess.objects.filter(guesser=user).delete()
    SecretDeal.objects.filter(proposed_by=user).delete()
    Ledger.objects.filter(owner=user).delete()
    Redemption.objects.filter(requested_by=user).delete()
    DeckOptIn.objects.filter(user=user).delete()
    PlaybookOptIn.objects.filter(user=user).delete()
    WeeklyReviewOptIn.objects.filter(user=user).delete()

    user.username = f"deleted-{user_id}"
    user.email = f"deleted-{user_id}@invalid"
    user.first_name = ""
    user.last_name = ""
    user.display_name = ""
    user.pronouns = ""
    user.bio = ""
    user.password = make_password(None)
    user.is_active = False
    user.is_staff = False
    user.is_superuser = False
    user.age_verified = False
    user.tos_accepted_at = None
    user.is_safe_mode_active = False
    user.last_login = None
    user.save()

    AuditEntry.objects.create(
        actor=None,
        action="gdpr.delete",
        target_type="accounts.user",
        target_id=str(user_id),
        metadata={"anonymized": True},
    )
    return {
        "user_id": user_id,
        "memberships_revoked": True,
        "wishes_redacted": True,
        "check_ins_deleted": True,
    }
