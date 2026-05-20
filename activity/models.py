"""
Activity Models
Automated action history logging: who did what, when.
"""

from django.db import models
from django.contrib.auth.models import User
from django.contrib.contenttypes.models import ContentType
from django.contrib.contenttypes.fields import GenericForeignKey


class ActivityLog(models.Model):
    """Records every significant user action in the system."""

    ACTION_CHOICES = [
        ('create', 'Created'),
        ('update', 'Updated'),
        ('delete', 'Deleted'),
        ('restore', 'Restored'),
        ('login', 'Logged In'),
        ('logout', 'Logged Out'),
        ('assign', 'Assigned'),
        ('unassign', 'Unassigned'),
        ('complete', 'Completed'),
        ('comment', 'Commented'),
        ('upload', 'Uploaded'),
        ('message', 'Sent Message'),
    ]

    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name='activity_logs')
    action = models.CharField(max_length=20, choices=ACTION_CHOICES)
    description = models.TextField()

    # Generic FK to any model object
    content_type = models.ForeignKey(ContentType, on_delete=models.SET_NULL, null=True, blank=True)
    object_id = models.PositiveIntegerField(null=True, blank=True)
    content_object = GenericForeignKey('content_type', 'object_id')

    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=500, blank=True)
    timestamp = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-timestamp']
        verbose_name = 'Activity Log'
        verbose_name_plural = 'Activity Logs'

    def __str__(self):
        user = self.user.username if self.user else 'System'
        return f'{user} {self.action} at {self.timestamp:%Y-%m-%d %H:%M}'

    @classmethod
    def log(cls, user, action, description, obj=None, request=None):
        """Convenience method to create a log entry."""
        kwargs = {
            'user': user,
            'action': action,
            'description': description,
        }
        if obj is not None:
            kwargs['content_type'] = ContentType.objects.get_for_model(obj)
            kwargs['object_id'] = obj.pk
        if request:
            kwargs['ip_address'] = get_client_ip(request)
            kwargs['user_agent'] = request.META.get('HTTP_USER_AGENT', '')[:500]
        return cls.objects.create(**kwargs)


def get_client_ip(request):
    """Extract real client IP, accounting for proxies."""
    x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
    if x_forwarded_for:
        return x_forwarded_for.split(',')[0].strip()
    return request.META.get('REMOTE_ADDR')
