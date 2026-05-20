"""
Accounts Views
Handles authentication, profile management, and admin user management.
"""

from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.contrib import messages
from django.http import JsonResponse
from django.views.decorators.http import require_POST
from django.core.paginator import Paginator

from .models import UserProfile
from activity.models import ActivityLog


def login_view(request):
    """Handle user login with session creation."""
    if request.user.is_authenticated:
        return redirect('dashboard')

    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '')
        user = authenticate(request, username=username, password=password)

        if user is not None:
            if user.is_active:
                login(request, user)
                ActivityLog.log(user, 'login', f'User {username} logged in', request=request)
                next_url = request.GET.get('next', '/dashboard/')
                return redirect(next_url)
            else:
                messages.error(request, 'Your account has been deactivated. Please contact an administrator.')
        else:
            messages.error(request, 'Invalid username or password. Please try again.')

    return render(request, 'accounts/login.html')


def logout_view(request):
    """Handle user logout."""
    if request.user.is_authenticated:
        ActivityLog.log(request.user, 'logout', f'User {request.user.username} logged out', request=request)
    logout(request)
    return redirect('login')


@login_required
def profile_view(request):
    """User profile page with edit capability."""
    profile, _ = UserProfile.objects.get_or_create(user=request.user)

    if request.method == 'POST':
        # Update user fields
        request.user.first_name = request.POST.get('first_name', '').strip()
        request.user.last_name = request.POST.get('last_name', '').strip()
        request.user.email = request.POST.get('email', '').strip()
        request.user.save()

        # Update profile fields
        profile.bio = request.POST.get('bio', '').strip()
        profile.phone = request.POST.get('phone', '').strip()
        profile.department = request.POST.get('department', '').strip()
        if 'avatar' in request.FILES:
            profile.avatar = request.FILES['avatar']
        profile.save()

        ActivityLog.log(request.user, 'update', 'Updated profile', obj=profile, request=request)
        messages.success(request, 'Profile updated successfully.')
        return redirect('profile')

    recent_activity = ActivityLog.objects.filter(user=request.user).order_by('-timestamp')[:10]
    return render(request, 'accounts/profile.html', {
        'profile': profile,
        'recent_activity': recent_activity,
    })


@login_required
def user_list_view(request):
    """Admin-only: list all users with activation toggle capability."""
    profile = getattr(request.user, 'profile', None)
    if not profile or profile.role != 'admin':
        messages.error(request, 'Access denied. Admin only.')
        return redirect('dashboard')

    users = User.objects.select_related('profile').all().order_by('username')
    paginator = Paginator(users, 20)
    page = request.GET.get('page', 1)
    users_page = paginator.get_page(page)

    return render(request, 'accounts/user_list.html', {'users': users_page})


@login_required
@require_POST
def toggle_user_active(request, user_id):
    """Admin-only: toggle a user's active state."""
    profile = getattr(request.user, 'profile', None)
    if not profile or profile.role != 'admin':
        return JsonResponse({'error': 'Unauthorized'}, status=403)

    target_user = get_object_or_404(User, pk=user_id)
    if target_user == request.user:
        return JsonResponse({'error': 'Cannot deactivate yourself'}, status=400)

    target_user.is_active = not target_user.is_active
    target_user.save()

    action = 'activated' if target_user.is_active else 'deactivated'
    ActivityLog.log(
        request.user, 'update',
        f'Admin {request.user.username} {action} user {target_user.username}',
        obj=target_user, request=request
    )
    return JsonResponse({'active': target_user.is_active, 'message': f'User {action} successfully.'})


@login_required
def user_detail_view(request, user_id):
    """View another user's profile (admin/manager)."""
    profile = getattr(request.user, 'profile', None)
    if not profile or profile.role not in ('admin', 'manager'):
        messages.error(request, 'Access denied.')
        return redirect('dashboard')

    target_user = get_object_or_404(User, pk=user_id)
    target_profile, _ = UserProfile.objects.get_or_create(user=target_user)
    activity = ActivityLog.objects.filter(user=target_user).order_by('-timestamp')[:20]

    return render(request, 'accounts/user_detail.html', {
        'target_user': target_user,
        'target_profile': target_profile,
        'activity': activity,
    })


@login_required
def create_user_view(request):
    """Admin: Create a new user."""
    profile = getattr(request.user, 'profile', None)
    if not profile or profile.role != 'admin':
        messages.error(request, 'Access denied. Admin only.')
        return redirect('dashboard')

    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        email = request.POST.get('email', '').strip()
        first_name = request.POST.get('first_name', '').strip()
        last_name = request.POST.get('last_name', '').strip()
        password = request.POST.get('password', '')
        role = request.POST.get('role', 'employee')

        if User.objects.filter(username=username).exists():
            messages.error(request, f'Username "{username}" is already taken.')
        else:
            user = User.objects.create_user(
                username=username,
                email=email,
                password=password,
                first_name=first_name,
                last_name=last_name,
            )
            user_profile, _ = UserProfile.objects.get_or_create(user=user)
            user_profile.role = role
            user_profile.save()
            ActivityLog.log(request.user, 'create', f'Created user {username} with role {role}', obj=user, request=request)
            messages.success(request, f'User "{username}" created successfully.')
            return redirect('user_list')

    return render(request, 'accounts/create_user.html')
