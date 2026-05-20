"""Context processors for accounts app."""

from .models import UserProfile


def user_role(request):
    """Inject user role and profile into every template context."""
    if request.user.is_authenticated:
        profile, _ = UserProfile.objects.get_or_create(user=request.user)
        return {
            'user_profile': profile,
            'user_role': profile.role,
            'is_admin': profile.role == 'admin',
            'is_manager': profile.role in ('admin', 'manager'),
        }
    return {
        'user_profile': None,
        'user_role': None,
        'is_admin': False,
        'is_manager': False,
    }
