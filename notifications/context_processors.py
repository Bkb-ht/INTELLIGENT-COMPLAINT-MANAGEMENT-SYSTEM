"""Template context processor exposing unread notification counts."""

def unread_notifications(request):
    if not request.user.is_authenticated:
        return {"unread_notification_count": 0, "recent_notifications": []}
    qs = request.user.notifications.select_related("complaint").filter(is_read=False)
    return {
        "unread_notification_count": qs.count(),
        "recent_notifications": list(qs[:5]),
    }
