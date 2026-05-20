"""
Projects Views
Dashboard, project management, Kanban board, analytics.
"""

import json
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.contrib import messages
from django.http import JsonResponse
from django.views.decorators.http import require_POST, require_http_methods
from django.db.models import Count, Q
from django.utils import timezone

from .models import Project, ProjectMember
from tasks.models import Task
from activity.models import ActivityLog
from accounts.models import UserProfile


@login_required
def dashboard_view(request):
    """
    Main dashboard: stats overview, recent tasks, project list.
    Accessible to all authenticated users (filtered by role).
    """
    user = request.user
    profile, _ = UserProfile.objects.get_or_create(user=user)

    # Role-based project visibility
    if profile.role == 'admin':
        projects = Project.objects.filter(is_deleted=False).select_related('owner')
        all_tasks = Task.objects.filter(is_deleted=False)
    elif profile.role == 'manager':
        projects = Project.objects.filter(
            Q(owner=user) | Q(members=user), is_deleted=False
        ).distinct().select_related('owner')
        all_tasks = Task.objects.filter(
            Q(project__in=projects), is_deleted=False
        )
    else:
        projects = Project.objects.filter(members=user, is_deleted=False).select_related('owner')
        all_tasks = Task.objects.filter(assignees=user, is_deleted=False)

    # Stats for dashboard cards
    stats = {
        'total_projects': projects.count(),
        'active_projects': projects.filter(status='active').count(),
        'total_tasks': all_tasks.count(),
        'completed_tasks': all_tasks.filter(status='completed').count(),
        'in_progress_tasks': all_tasks.filter(status='in_progress').count(),
        'overdue_tasks': all_tasks.filter(
            due_date__lt=timezone.now().date(),
            status__in=['todo', 'in_progress', 'in_review']
        ).count(),
    }

    # Recent activity
    if profile.role == 'admin':
        recent_activity = ActivityLog.objects.select_related('user').order_by('-timestamp')[:15]
    else:
        recent_activity = ActivityLog.objects.filter(user=user).order_by('-timestamp')[:10]

    # My upcoming tasks (due in next 7 days)
    upcoming_tasks = Task.objects.filter(
        assignees=user,
        is_deleted=False,
        status__in=['todo', 'in_progress'],
        due_date__gte=timezone.now().date(),
        due_date__lte=(timezone.now() + timezone.timedelta(days=7)).date()
    ).order_by('due_date')[:5]

    # Chart data: task status distribution
    chart_data = {
        'status': {
            'labels': ['To Do', 'In Progress', 'In Review', 'Completed'],
            'data': [
                all_tasks.filter(status='todo').count(),
                all_tasks.filter(status='in_progress').count(),
                all_tasks.filter(status='in_review').count(),
                all_tasks.filter(status='completed').count(),
            ]
        },
        'priority': {
            'labels': ['Low', 'Medium', 'High', 'Urgent'],
            'data': [
                all_tasks.filter(priority='low').count(),
                all_tasks.filter(priority='medium').count(),
                all_tasks.filter(priority='high').count(),
                all_tasks.filter(priority='urgent').count(),
            ]
        }
    }

    return render(request, 'projects/dashboard.html', {
        'projects': projects[:6],
        'stats': stats,
        'recent_activity': recent_activity,
        'upcoming_tasks': upcoming_tasks,
        'chart_data': json.dumps(chart_data),
    })


@login_required
def project_list_view(request):
    """List all accessible projects with filtering."""
    user = request.user
    profile, _ = UserProfile.objects.get_or_create(user=user)

    if profile.role == 'admin':
        projects = Project.objects.filter(is_deleted=False)
    elif profile.role == 'manager':
        projects = Project.objects.filter(
            Q(owner=user) | Q(members=user), is_deleted=False
        ).distinct()
    else:
        projects = Project.objects.filter(members=user, is_deleted=False)

    # Filter query params
    status_filter = request.GET.get('status', '')
    priority_filter = request.GET.get('priority', '')
    search = request.GET.get('search', '').strip()

    if status_filter:
        projects = projects.filter(status=status_filter)
    if priority_filter:
        projects = projects.filter(priority=priority_filter)
    if search:
        projects = projects.filter(Q(name__icontains=search) | Q(description__icontains=search))

    projects = projects.select_related('owner').order_by('-created_at')

    return render(request, 'projects/project_list.html', {
        'projects': projects,
        'status_filter': status_filter,
        'priority_filter': priority_filter,
        'search': search,
    })


@login_required
def project_create_view(request):
    """Create a new project (managers and admins only)."""
    profile, _ = UserProfile.objects.get_or_create(user=request.user)
    if not profile.is_manager:
        messages.error(request, 'Only managers can create projects.')
        return redirect('project_list')

    if request.method == 'POST':
        name = request.POST.get('name', '').strip()
        description = request.POST.get('description', '').strip()
        status = request.POST.get('status', 'active')
        priority = request.POST.get('priority', 'medium')
        start_date = request.POST.get('start_date') or None
        due_date = request.POST.get('due_date') or None
        member_ids = request.POST.getlist('members')

        if not name:
            messages.error(request, 'Project name is required.')
        else:
            project = Project.objects.create(
                name=name, description=description, status=status,
                priority=priority, owner=request.user,
                start_date=start_date, due_date=due_date
            )
            # Add owner as owner-role member
            ProjectMember.objects.create(project=project, user=request.user, role='owner')
            # Add selected members
            for uid in member_ids:
                try:
                    member = User.objects.get(pk=uid)
                    if member != request.user:
                        ProjectMember.objects.get_or_create(project=project, user=member, defaults={'role': 'member'})
                except User.DoesNotExist:
                    pass

            ActivityLog.log(request.user, 'create', f'Created project "{name}"', obj=project, request=request)
            messages.success(request, f'Project "{name}" created successfully.')
            return redirect('project_detail', pk=project.pk)

    all_users = User.objects.filter(is_active=True).exclude(pk=request.user.pk).select_related('profile')
    return render(request, 'projects/project_form.html', {'all_users': all_users, 'action': 'Create'})


@login_required
def project_detail_view(request, pk):
    """Project detail page with task list, members, and progress."""
    project = get_object_or_404(Project, pk=pk, is_deleted=False)
    user = request.user
    profile, _ = UserProfile.objects.get_or_create(user=user)

    # Access check
    is_member = project.members.filter(pk=user.pk).exists()
    is_owner = project.owner == user
    if not (profile.role == 'admin' or is_member or is_owner):
        messages.error(request, 'You do not have access to this project.')
        return redirect('project_list')

    tasks = project.tasks.filter(is_deleted=False).prefetch_related('assignees').order_by('status', 'priority')
    members = project.memberships.select_related('user', 'user__profile').all()

    # Filter tasks
    status_filter = request.GET.get('status', '')
    priority_filter = request.GET.get('priority', '')
    assignee_filter = request.GET.get('assignee', '')
    if status_filter:
        tasks = tasks.filter(status=status_filter)
    if priority_filter:
        tasks = tasks.filter(priority=priority_filter)
    if assignee_filter:
        tasks = tasks.filter(assignees__pk=assignee_filter)

    return render(request, 'projects/project_detail.html', {
        'project': project,
        'tasks': tasks,
        'members': members,
        'is_owner': is_owner or profile.role == 'admin',
        'status_filter': status_filter,
        'priority_filter': priority_filter,
        'assignee_filter': assignee_filter,
    })


@login_required
def project_edit_view(request, pk):
    """Edit project details."""
    project = get_object_or_404(Project, pk=pk, is_deleted=False)
    profile, _ = UserProfile.objects.get_or_create(user=request.user)

    # Only owner or admin can edit
    if not (project.owner == request.user or profile.role == 'admin'):
        messages.error(request, 'You do not have permission to edit this project.')
        return redirect('project_detail', pk=pk)

    if request.method == 'POST':
        project.name = request.POST.get('name', project.name).strip()
        project.description = request.POST.get('description', '').strip()
        project.status = request.POST.get('status', project.status)
        project.priority = request.POST.get('priority', project.priority)
        project.start_date = request.POST.get('start_date') or None
        project.due_date = request.POST.get('due_date') or None
        project.save()

        # Sync members
        new_member_ids = set(int(x) for x in request.POST.getlist('members') if x)
        current_member_ids = set(project.memberships.exclude(role='owner').values_list('user_id', flat=True))
        # Add new members
        for uid in new_member_ids - current_member_ids:
            ProjectMember.objects.get_or_create(project=project, user_id=uid, defaults={'role': 'member'})
        # Remove removed members
        for uid in current_member_ids - new_member_ids:
            ProjectMember.objects.filter(project=project, user_id=uid).exclude(role='owner').delete()

        ActivityLog.log(request.user, 'update', f'Updated project "{project.name}"', obj=project, request=request)
        messages.success(request, 'Project updated successfully.')
        return redirect('project_detail', pk=pk)

    all_users = User.objects.filter(is_active=True).exclude(pk=request.user.pk).select_related('profile')
    current_member_ids = list(project.memberships.exclude(role='owner').values_list('user_id', flat=True))
    return render(request, 'projects/project_form.html', {
        'project': project,
        'all_users': all_users,
        'current_member_ids': current_member_ids,
        'action': 'Edit'
    })


@login_required
@require_POST
def project_delete_view(request, pk):
    """Soft-delete a project (moves to recycle bin)."""
    project = get_object_or_404(Project, pk=pk, is_deleted=False)
    profile, _ = UserProfile.objects.get_or_create(user=request.user)
    if not (project.owner == request.user or profile.role == 'admin'):
        messages.error(request, 'Permission denied.')
        return redirect('project_detail', pk=pk)
    project.soft_delete()
    ActivityLog.log(request.user, 'delete', f'Deleted project "{project.name}"', obj=project, request=request)
    messages.success(request, f'Project "{project.name}" moved to recycle bin.')
    return redirect('project_list')


@login_required
def kanban_view(request, pk):
    """Interactive Kanban board for a project."""
    project = get_object_or_404(Project, pk=pk, is_deleted=False)
    user = request.user
    profile, _ = UserProfile.objects.get_or_create(user=user)

    is_member = project.members.filter(pk=user.pk).exists()
    if not (profile.role == 'admin' or is_member or project.owner == user):
        messages.error(request, 'Access denied.')
        return redirect('project_list')

    tasks_by_status = {
        'todo': list(project.tasks.filter(is_deleted=False, status='todo').prefetch_related('assignees').order_by('order')),
        'in_progress': list(project.tasks.filter(is_deleted=False, status='in_progress').prefetch_related('assignees').order_by('order')),
        'in_review': list(project.tasks.filter(is_deleted=False, status='in_review').prefetch_related('assignees').order_by('order')),
        'completed': list(project.tasks.filter(is_deleted=False, status='completed').prefetch_related('assignees').order_by('order')),
    }

    col_definitions = [
        ('todo',        'To Do',       '#94a3b8', '#1a2333'),
        ('in_progress', 'In Progress', '#3b82f6', '#1a2740'),
        ('in_review',   'In Review',   '#f59e0b', '#2a2415'),
        ('completed',   'Completed',   '#22c55e', '#152a1e'),
    ]
    for col_key in tasks_by_status:
        for t in tasks_by_status[col_key]:
            t.subtask_completed, t.subtask_total = t.subtask_progress

    return render(request, 'projects/kanban.html', {
        'project': project,
        'tasks_by_status': tasks_by_status,
        'members': project.members.all(),
        'col_definitions': col_definitions,
    })


@login_required
@require_POST
def kanban_update_task(request):
    """AJAX endpoint: update task status/order from Kanban drag-drop."""
    try:
        data = json.loads(request.body)
        task_id = data.get('task_id')
        new_status = data.get('status')
        new_order = data.get('order', 0)

        task = get_object_or_404(Task, pk=task_id, is_deleted=False)
        profile, _ = UserProfile.objects.get_or_create(user=request.user)
        is_member = task.project.members.filter(pk=request.user.pk).exists()
        if not (profile.role == 'admin' or is_member or task.project.owner == request.user):
            return JsonResponse({'error': 'Unauthorized'}, status=403)

        old_status = task.status
        task.status = new_status
        task.order = new_order
        task.save()

        if old_status != new_status:
            ActivityLog.log(
                request.user, 'update',
                f'Moved task "{task.title}" from {old_status} to {new_status}',
                obj=task, request=request
            )

        return JsonResponse({'success': True, 'task_id': task.pk, 'status': task.status})
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=400)


@login_required
def recycle_bin_view(request):
    """Recycle bin: list soft-deleted projects and tasks with restore/purge options."""
    profile, _ = UserProfile.objects.get_or_create(user=request.user)

    if profile.role == 'admin':
        deleted_projects = Project.objects.filter(is_deleted=True).order_by('-deleted_at')
        deleted_tasks = Task.objects.filter(is_deleted=True).order_by('-deleted_at')
    elif profile.role == 'manager':
        deleted_projects = Project.objects.filter(is_deleted=True, owner=request.user).order_by('-deleted_at')
        deleted_tasks = Task.objects.filter(is_deleted=True, created_by=request.user).order_by('-deleted_at')
    else:
        deleted_projects = Project.objects.none()
        deleted_tasks = Task.objects.filter(is_deleted=True, created_by=request.user).order_by('-deleted_at')

    return render(request, 'projects/recycle_bin.html', {
        'deleted_projects': deleted_projects,
        'deleted_tasks': deleted_tasks,
    })


@login_required
@require_POST
def restore_project(request, pk):
    project = get_object_or_404(Project, pk=pk, is_deleted=True)
    profile, _ = UserProfile.objects.get_or_create(user=request.user)
    if not (project.owner == request.user or profile.role == 'admin'):
        messages.error(request, 'Permission denied.')
        return redirect('recycle_bin')
    project.restore()
    ActivityLog.log(request.user, 'restore', f'Restored project "{project.name}"', obj=project, request=request)
    messages.success(request, f'Project "{project.name}" restored.')
    return redirect('recycle_bin')


@login_required
@require_POST
def purge_project(request, pk):
    project = get_object_or_404(Project, pk=pk, is_deleted=True)
    profile, _ = UserProfile.objects.get_or_create(user=request.user)
    if not profile.role == 'admin':
        messages.error(request, 'Only admins can permanently delete projects.')
        return redirect('recycle_bin')
    name = project.name
    project.delete()
    ActivityLog.log(request.user, 'delete', f'Permanently deleted project "{name}"', request=request)
    messages.success(request, f'Project "{name}" permanently deleted.')
    return redirect('recycle_bin')


@login_required
def analytics_view(request):
    """Analytics dashboard with Chart.js charts and JS filtering."""
    profile, _ = UserProfile.objects.get_or_create(user=request.user)

    if profile.role == 'admin':
        projects = Project.objects.filter(is_deleted=False)
        tasks = Task.objects.filter(is_deleted=False)
    elif profile.role == 'manager':
        projects = Project.objects.filter(
            Q(owner=request.user) | Q(members=request.user), is_deleted=False
        ).distinct()
        tasks = Task.objects.filter(project__in=projects, is_deleted=False)
    else:
        projects = Project.objects.filter(members=request.user, is_deleted=False)
        tasks = Task.objects.filter(assignees=request.user, is_deleted=False)

    # Workload by user
    users = User.objects.filter(is_active=True).select_related('profile')
    workload_data = []
    for u in users:
        count = tasks.filter(assignees=u).count()
        if count > 0:
            workload_data.append({'name': u.get_full_name() or u.username, 'count': count})

    chart_data = {
        'status': {
            'labels': ['To Do', 'In Progress', 'In Review', 'Completed'],
            'data': [
                tasks.filter(status='todo').count(),
                tasks.filter(status='in_progress').count(),
                tasks.filter(status='in_review').count(),
                tasks.filter(status='completed').count(),
            ],
            'colors': ['#94a3b8', '#3b82f6', '#f59e0b', '#22c55e']
        },
        'priority': {
            'labels': ['Low', 'Medium', 'High', 'Urgent'],
            'data': [
                tasks.filter(priority='low').count(),
                tasks.filter(priority='medium').count(),
                tasks.filter(priority='high').count(),
                tasks.filter(priority='urgent').count(),
            ],
            'colors': ['#22c55e', '#f59e0b', '#ef4444', '#7c3aed']
        },
        'workload': {
            'labels': [w['name'] for w in workload_data],
            'data': [w['count'] for w in workload_data],
        },
        'projects': {
            'labels': ['Active', 'On Hold', 'Completed', 'Archived'],
            'data': [
                projects.filter(status='active').count(),
                projects.filter(status='on_hold').count(),
                projects.filter(status='completed').count(),
                projects.filter(status='archived').count(),
            ]
        }
    }

    # All tasks serialized for client-side filtering
    all_tasks_data = []
    for t in tasks.select_related('project', 'created_by').prefetch_related('assignees'):
        all_tasks_data.append({
            'id': t.pk,
            'title': t.title,
            'status': t.status,
            'priority': t.priority,
            'project': t.project.name,
            'assignees': [a.get_full_name() or a.username for a in t.assignees.all()],
            'due_date': t.due_date.isoformat() if t.due_date else '',
        })

    return render(request, 'projects/analytics.html', {
        'chart_data': json.dumps(chart_data),
        'all_tasks_data': json.dumps(all_tasks_data),
        'projects': projects,
        'tasks_count': tasks.count(),
    })


# Add col_definitions context to kanban_view — patch
# (already included inline above; this ensures it's in context)
_KANBAN_COLS = [
    ('todo',        'To Do',      '#94a3b8', '#1a2333'),
    ('in_progress', 'In Progress','#3b82f6', '#1a2740'),
    ('in_review',   'In Review',  '#f59e0b', '#2a2415'),
    ('completed',   'Completed',  '#22c55e', '#152a1e'),
]
