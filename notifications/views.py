"""Views for listing and marking notifications read."""

from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST
from .models import Notification


@login_required
def notification_list_view(request):
    notifications = request.user.notifications.select_related("complaint").all()[:100]
    return render(
        request,
        "notifications/notification_list.html",
        {"notifications": notifications},
    )


@login_required
@require_POST
def mark_read_view(request, pk: int):
    notif = get_object_or_404(Notification, pk=pk, user=request.user)
    notif.is_read = True
    notif.save(update_fields=["is_read"])
    next_url = request.POST.get("next") or request.META.get("HTTP_REFERER")
    if notif.complaint and request.POST.get("open_complaint") == "1":
        return redirect("complaints:detail", reference_no=notif.complaint.reference_no)
    if next_url:
        return redirect(next_url)
    return redirect("notifications:list")


@login_required
@require_POST
def mark_all_read_view(request):
    request.user.notifications.filter(is_read=False).update(is_read=True)
    return redirect("notifications:list")
