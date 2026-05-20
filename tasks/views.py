"""
Tasks Views
Full task lifecycle: create, read, update, delete, subtasks, comments, attachments.
"""

import os
import json
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.contrib import messages
from django.http import JsonResponse
from django.views.decorators.http import require_POST
from django.db.models import Q

from .models import Task, Subtask, TaskComment, TaskAttachment
from projects.models import Project
from accounts.models import UserProfile
from activity.models import ActivityLog


@login_required
def task_create_view(request, project_pk):
    """Create a new task in a project."""
    project = get_object_or_404(Project, pk=project_pk, is_deleted=False)
    profile, _ = UserProfile.objects.get_or_create(user=request.user)

    is_member = project.members.filter(pk=request.user.pk).exists()
    if not (profile.is_manager or is_member or project.owner == request.user):
        messages.error(request, 'Access denied.')
        return redirect('project_detail', pk=project_pk)

    if request.method == 'POST':
        title = request.POST.get('title', '').strip()
        description = request.POST.get('description', '').strip()
        status = request.POST.get('status', 'todo')
        priority = request.POST.get('priority', 'medium')
        due_date = request.POST.get('due_date') or None
        estimated_hours = request.POST.get('estimated_hours') or None
        assignee_ids = request.POST.getlist('assignees')

        if not title:
            messages.error(request, 'Task title is required.')
        else:
            task = Task.objects.create(
                title=title, description=description, project=project,
                created_by=request.user, status=status, priority=priority,
                due_date=due_date, estimated_hours=estimated_hours
            )
            for uid in assignee_ids:
                try:
                    task.assignees.add(User.objects.get(pk=uid))
                except User.DoesNotExist:
                    pass

            ActivityLog.log(request.user, 'create', f'Created task "{title}" in {project.name}', obj=task, request=request)
            messages.success(request, f'Task "{title}" created.')
            return redirect('task_detail', pk=task.pk)

    members = project.members.filter(is_active=True).select_related('profile')
    return render(request, 'tasks/task_form.html', {
        'project': project,
        'members': members,
        'action': 'Create',
    })


@login_required
def task_detail_view(request, pk):
    """Detailed task view with subtasks, comments, attachments."""
    task = get_object_or_404(Task, pk=pk, is_deleted=False)
    profile, _ = UserProfile.objects.get_or_create(user=request.user)

    is_assignee = task.assignees.filter(pk=request.user.pk).exists()
    is_member = task.project.members.filter(pk=request.user.pk).exists()
    if not (profile.role == 'admin' or is_assignee or is_member or task.project.owner == request.user):
        messages.error(request, 'Access denied.')
        return redirect('project_list')

    subtasks = task.subtasks.order_by('order', 'created_at')
    comments = task.comments.filter(parent=None).prefetch_related('replies__author').select_related('author', 'author__profile')
    attachments = task.attachments.select_related('uploaded_by')

    # Handle new comment submission
    if request.method == 'POST' and 'comment_content' in request.POST:
        content = request.POST.get('comment_content', '').strip()
        parent_id = request.POST.get('parent_id')
        if content:
            comment = TaskComment.objects.create(
                task=task, author=request.user, content=content,
                parent_id=parent_id if parent_id else None
            )
            ActivityLog.log(request.user, 'comment', f'Commented on task "{task.title}"', obj=task, request=request)
            messages.success(request, 'Comment added.')
        return redirect('task_detail', pk=pk)

    completed, total = task.subtask_progress
    return render(request, 'tasks/task_detail.html', {
        'task': task,
        'subtasks': subtasks,
        'comments': comments,
        'attachments': attachments,
        'subtask_completed': completed,
        'subtask_total': total,
        'subtask_pct': task.subtask_percentage,
        'project_members': task.project.members.all(),
    })


@login_required
def task_edit_view(request, pk):
    """Edit an existing task."""
    task = get_object_or_404(Task, pk=pk, is_deleted=False)
    profile, _ = UserProfile.objects.get_or_create(user=request.user)

    can_edit = (profile.is_manager or task.created_by == request.user
                or task.project.owner == request.user or profile.role == 'admin')
    if not can_edit:
        messages.error(request, 'Permission denied.')
        return redirect('task_detail', pk=pk)

    if request.method == 'POST':
        task.title = request.POST.get('title', task.title).strip()
        task.description = request.POST.get('description', '').strip()
        task.status = request.POST.get('status', task.status)
        task.priority = request.POST.get('priority', task.priority)
        task.due_date = request.POST.get('due_date') or None
        task.estimated_hours = request.POST.get('estimated_hours') or None
        task.save()

        # Sync assignees
        new_assignee_ids = set(int(x) for x in request.POST.getlist('assignees') if x)
        task.assignees.set(User.objects.filter(pk__in=new_assignee_ids))

        ActivityLog.log(request.user, 'update', f'Updated task "{task.title}"', obj=task, request=request)
        messages.success(request, 'Task updated successfully.')
        return redirect('task_detail', pk=pk)

    members = task.project.members.filter(is_active=True)
    current_assignee_ids = list(task.assignees.values_list('id', flat=True))
    return render(request, 'tasks/task_form.html', {
        'task': task,
        'project': task.project,
        'members': members,
        'current_assignee_ids': current_assignee_ids,
        'action': 'Edit',
    })


@login_required
@require_POST
def task_delete_view(request, pk):
    """Soft-delete a task."""
    task = get_object_or_404(Task, pk=pk, is_deleted=False)
    profile, _ = UserProfile.objects.get_or_create(user=request.user)
    can_delete = (profile.is_manager or task.created_by == request.user or profile.role == 'admin')
    if not can_delete:
        messages.error(request, 'Permission denied.')
        return redirect('task_detail', pk=pk)
    project_pk = task.project_id
    task.soft_delete()
    ActivityLog.log(request.user, 'delete', f'Deleted task "{task.title}"', obj=task, request=request)
    messages.success(request, f'Task moved to recycle bin.')
    return redirect('project_detail', pk=project_pk)


@login_required
@require_POST
def restore_task(request, pk):
    """Restore a soft-deleted task."""
    task = get_object_or_404(Task, pk=pk, is_deleted=True)
    task.restore()
    ActivityLog.log(request.user, 'restore', f'Restored task "{task.title}"', obj=task, request=request)
    messages.success(request, f'Task "{task.title}" restored.')
    return redirect('recycle_bin')


@login_required
@require_POST
def purge_task(request, pk):
    """Permanently delete a task."""
    task = get_object_or_404(Task, pk=pk, is_deleted=True)
    profile, _ = UserProfile.objects.get_or_create(user=request.user)
    if not (profile.role == 'admin' or task.created_by == request.user):
        messages.error(request, 'Permission denied.')
        return redirect('recycle_bin')
    title = task.title
    task.delete()
    ActivityLog.log(request.user, 'delete', f'Permanently deleted task "{title}"', request=request)
    messages.success(request, f'Task "{title}" permanently deleted.')
    return redirect('recycle_bin')


# ── Subtask API ────────────────────────────────────────────────────────────────

@login_required
@require_POST
def subtask_create(request, task_pk):
    """Add a subtask via AJAX."""
    task = get_object_or_404(Task, pk=task_pk, is_deleted=False)
    data = json.loads(request.body)
    title = data.get('title', '').strip()
    if not title:
        return JsonResponse({'error': 'Title required'}, status=400)
    subtask = Subtask.objects.create(task=task, title=title)
    return JsonResponse({
        'id': subtask.pk,
        'title': subtask.title,
        'is_completed': subtask.is_completed,
        'percentage': task.subtask_percentage,
    })


@login_required
@require_POST
def subtask_toggle(request, pk):
    """Toggle subtask completion via AJAX."""
    subtask = get_object_or_404(Subtask, pk=pk)
    subtask.toggle(request.user)
    return JsonResponse({
        'id': subtask.pk,
        'is_completed': subtask.is_completed,
        'percentage': subtask.task.subtask_percentage,
        'completed': subtask.task.subtask_progress[0],
        'total': subtask.task.subtask_progress[1],
    })


@login_required
@require_POST
def subtask_delete(request, pk):
    """Delete a subtask via AJAX."""
    subtask = get_object_or_404(Subtask, pk=pk)
    task = subtask.task
    subtask.delete()
    return JsonResponse({'percentage': task.subtask_percentage})


# ── Attachment upload/delete ───────────────────────────────────────────────────

@login_required
@require_POST
def upload_attachment(request, task_pk):
    """Handle file attachment upload for a task."""
    task = get_object_or_404(Task, pk=task_pk, is_deleted=False)
    if 'file' not in request.FILES:
        messages.error(request, 'No file selected.')
        return redirect('task_detail', pk=task_pk)

    f = request.FILES['file']
    if f.size > 10 * 1024 * 1024:
        messages.error(request, 'File too large (max 10MB).')
        return redirect('task_detail', pk=task_pk)

    attachment = TaskAttachment(
        task=task,
        uploaded_by=request.user,
        original_name=f.name,
        file=f,
        file_size=f.size,
    )
    attachment.detect_file_type()
    attachment.save()

    ActivityLog.log(request.user, 'upload', f'Uploaded "{f.name}" to task "{task.title}"', obj=task, request=request)
    messages.success(request, f'File "{f.name}" uploaded.')
    return redirect('task_detail', pk=task_pk)


@login_required
@require_POST
def delete_attachment(request, pk):
    """Delete a file attachment."""
    attachment = get_object_or_404(TaskAttachment, pk=pk)
    task_pk = attachment.task_id
    # Delete file from disk
    if attachment.file and os.path.exists(attachment.file.path):
        os.remove(attachment.file.path)
    attachment.delete()
    messages.success(request, 'Attachment deleted.')
    return redirect('task_detail', pk=task_pk)


@login_required
def my_tasks_view(request):
    """Employee view: all tasks assigned to the current user."""
    tasks = Task.objects.filter(
        assignees=request.user,
        is_deleted=False
    ).select_related('project').prefetch_related('assignees').order_by('priority', 'due_date')

    status_filter = request.GET.get('status', '')
    priority_filter = request.GET.get('priority', '')
    if status_filter:
        tasks = tasks.filter(status=status_filter)
    if priority_filter:
        tasks = tasks.filter(priority=priority_filter)

    return render(request, 'tasks/my_tasks.html', {
        'tasks': tasks,
        'status_filter': status_filter,
        'priority_filter': priority_filter,
    })
