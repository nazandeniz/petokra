from .models import Notification
from .access import blocked_user_ids


def notification_counts(request):
    """Expose a small unread badge count to the shared site header."""
    if not request.user.is_authenticated:
        return {"unread_notification_count": 0}

    unread_count = Notification.objects.filter(
        recipient=request.user,
        read_at__isnull=True,
    ).exclude(
        actor_id__in=blocked_user_ids(request.user)
    ).count()
    return {"unread_notification_count": unread_count}
