"""Context processor to inject unread message count into all templates."""

from .models import DirectMessage


def unread_count(request):
    if request.user.is_authenticated:
        count = DirectMessage.objects.filter(recipient=request.user, is_read=False).count()
        return {'unread_dm_count': count}
    return {'unread_dm_count': 0}
