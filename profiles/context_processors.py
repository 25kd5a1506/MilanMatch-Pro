from django.conf import settings
from django.db.models import Q

from .models import Message


def registration_availability(request):
    return {"registration_enabled": not settings.PUBLIC_DEMO_MODE}


def unread_message_count(request):
    if not request.user.is_authenticated:
        return {"unread_message_count": 0}
    unread = Message.objects.filter(read_at__isnull=True).filter(
        Q(conversation__interest__sender=request.user)
        | Q(conversation__interest__receiver=request.user)
    ).exclude(sender=request.user)
    return {"unread_message_count": unread.count()}
