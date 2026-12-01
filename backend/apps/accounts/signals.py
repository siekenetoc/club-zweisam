from django.contrib.auth.signals import user_logged_out
from django.dispatch import receiver


@receiver(user_logged_out)
def clear_relationship_presence(sender, user, request, **kwargs):
    if user is None or not getattr(user, "pk", None):
        return
    from apps.accounts.models import User

    User.objects.filter(pk=user.pk).update(relationship_active_at=None)
    user.relationship_active_at = None
