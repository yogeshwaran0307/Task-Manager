"""Activity Views - System-wide action log for admins."""

from django.shortcuts import render
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.core.paginator import Paginator
from django.contrib.auth.models import User

from .models import ActivityLog


@login_required
def activity_log_view(request):
    """Full activity log (admin) or personal log (users)."""
    from accounts.models import UserProfile
    profile, _ = UserProfile.objects.get_or_create(user=request.user)

    if profile.role == 'admin':
        logs = ActivityLog.objects.select_related('user').all()
        # Filters
        user_filter = request.GET.get('user', '')
        action_filter = request.GET.get('action', '')
        if user_filter:
            logs = logs.filter(user__username__icontains=user_filter)
        if action_filter:
            logs = logs.filter(action=action_filter)
        users = User.objects.filter(is_active=True).order_by('username')
    else:
        logs = ActivityLog.objects.filter(user=request.user)
        users = []
        user_filter = ''
        action_filter = ''

    paginator = Paginator(logs.order_by('-timestamp'), 30)
    page = request.GET.get('page', 1)
    logs_page = paginator.get_page(page)

    return render(request, 'activity/activity_log.html', {
        'logs': logs_page,
        'users': users,
        'user_filter': user_filter,
        'action_filter': action_filter,
        'action_choices': ActivityLog.ACTION_CHOICES,
        'is_admin': profile.role == 'admin',
    })
