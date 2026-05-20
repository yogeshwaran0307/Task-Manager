"""
Messaging Models
Direct messages and team channel messaging.
"""

from django.db import models
from django.contrib.auth.models import User


class DirectMessage(models.Model):
    """Private message between two users."""

    sender = models.ForeignKey(User, on_delete=models.CASCADE, related_name='sent_messages')
    recipient = models.ForeignKey(User, on_delete=models.CASCADE, related_name='received_messages')
    content = models.TextField()
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at']
        verbose_name = 'Direct Message'
        verbose_name_plural = 'Direct Messages'

    def __str__(self):
        return f'{self.sender.username} → {self.recipient.username}'


class TeamChannel(models.Model):
    """A group messaging channel for a team or project."""

    name = models.CharField(max_length=100)
    description = models.TextField(blank=True)
    members = models.ManyToManyField(User, related_name='channels')
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name='created_channels')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Team Channel'
        verbose_name_plural = 'Team Channels'

    def __str__(self):
        return f'#{self.name}'

    def unread_count(self, user):
        read_ids = ChannelMessageRead.objects.filter(user=user).values_list('message_id', flat=True)
        return self.messages.exclude(id__in=read_ids).exclude(author=user).count()


class ChannelMessage(models.Model):
    """A message posted in a team channel."""

    channel = models.ForeignKey(TeamChannel, on_delete=models.CASCADE, related_name='messages')
    author = models.ForeignKey(User, on_delete=models.CASCADE, related_name='channel_messages')
    content = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['created_at']

    def __str__(self):
        return f'{self.author.username} in #{self.channel.name}'


class ChannelMessageRead(models.Model):
    """Tracks read receipts per user per message."""

    user = models.ForeignKey(User, on_delete=models.CASCADE)
    message = models.ForeignKey(ChannelMessage, on_delete=models.CASCADE)
    read_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('user', 'message')
