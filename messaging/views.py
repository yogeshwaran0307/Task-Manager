"""Messaging Views - Direct messages and team channels."""

from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.contrib import messages
from django.http import JsonResponse
from django.views.decorators.http import require_POST
from django.db.models import Q, Max

from .models import DirectMessage, TeamChannel, ChannelMessage, ChannelMessageRead
from activity.models import ActivityLog


@login_required
def inbox_view(request):
    """DM inbox: list of conversations."""
    user = request.user
    # Get distinct conversation partners
    sent_to = DirectMessage.objects.filter(sender=user).values_list('recipient_id', flat=True).distinct()
    received_from = DirectMessage.objects.filter(recipient=user).values_list('sender_id', flat=True).distinct()
    partner_ids = set(list(sent_to) + list(received_from))
    partners = User.objects.filter(pk__in=partner_ids).select_related('profile')

    # Unread count per partner
    unread_counts = {}
    for p in partners:
        unread_counts[p.pk] = DirectMessage.objects.filter(sender=p, recipient=user, is_read=False).count()

    channels = TeamChannel.objects.filter(members=user)
    all_users = User.objects.filter(is_active=True).exclude(pk=user.pk).select_related('profile')

    return render(request, 'messaging/inbox.html', {
        'partners': partners,
        'unread_counts': unread_counts,
        'channels': channels,
        'all_users': all_users,
    })


@login_required
def conversation_view(request, user_id):
    """Direct message conversation thread with a specific user."""
    other_user = get_object_or_404(User, pk=user_id)
    user = request.user

    # Mark received messages as read
    DirectMessage.objects.filter(sender=other_user, recipient=user, is_read=False).update(is_read=True)

    # Get full thread
    thread = DirectMessage.objects.filter(
        Q(sender=user, recipient=other_user) | Q(sender=other_user, recipient=user)
    ).select_related('sender').order_by('created_at')

    if request.method == 'POST':
        content = request.POST.get('content', '').strip()
        if content:
            DirectMessage.objects.create(sender=user, recipient=other_user, content=content)
            ActivityLog.log(user, 'message', f'Sent DM to {other_user.username}', request=request)
        return redirect('conversation', user_id=user_id)

    all_users = User.objects.filter(is_active=True).exclude(pk=user.pk).select_related('profile')
    return render(request, 'messaging/conversation.html', {
        'other_user': other_user,
        'thread': thread,
        'all_users': all_users,
    })


@login_required
def channel_view(request, channel_id):
    """Team channel message thread."""
    channel = get_object_or_404(TeamChannel, pk=channel_id, members=request.user)
    msg_list = channel.messages.select_related('author', 'author__profile').order_by('created_at')

    if request.method == 'POST':
        content = request.POST.get('content', '').strip()
        if content:
            msg = ChannelMessage.objects.create(channel=channel, author=request.user, content=content)
            ActivityLog.log(request.user, 'message', f'Posted in #{channel.name}', request=request)
        return redirect('channel', channel_id=channel_id)

    channels = TeamChannel.objects.filter(members=request.user)
    return render(request, 'messaging/channel.html', {
        'channel': channel,
        'channel_messages': msg_list,
        'channels': channels,
    })


@login_required
def create_channel_view(request):
    """Create a new team channel."""
    if request.method == 'POST':
        name = request.POST.get('name', '').strip().lower().replace(' ', '-')
        description = request.POST.get('description', '').strip()
        member_ids = request.POST.getlist('members')

        if name:
            channel = TeamChannel.objects.create(name=name, description=description, created_by=request.user)
            channel.members.add(request.user)
            for uid in member_ids:
                try:
                    channel.members.add(User.objects.get(pk=uid))
                except User.DoesNotExist:
                    pass
            messages.success(request, f'Channel #{name} created.')
            return redirect('channel', channel_id=channel.pk)

    all_users = User.objects.filter(is_active=True).exclude(pk=request.user.pk)
    return render(request, 'messaging/create_channel.html', {'all_users': all_users})
