"""
Tasks Models
Core task management: tasks, subtasks, comments, attachments, history.
"""

from django.db import models
from django.contrib.auth.models import User
from django.utils import timezone
from projects.models import Project


class Task(models.Model):
    """A work item within a project with full lifecycle management."""

    STATUS_CHOICES = [
        ('todo', 'To Do'),
        ('in_progress', 'In Progress'),
        ('in_review', 'In Review'),
        ('completed', 'Completed'),
    ]

    PRIORITY_CHOICES = [
        ('low', 'Low'),
        ('medium', 'Medium'),
        ('high', 'High'),
        ('urgent', 'Urgent'),
    ]

    title = models.CharField(max_length=300)
    description = models.TextField(blank=True)
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name='tasks')
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name='created_tasks')
    assignees = models.ManyToManyField(User, related_name='assigned_tasks', blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='todo')
    priority = models.CharField(max_length=10, choices=PRIORITY_CHOICES, default='medium')
    due_date = models.DateField(null=True, blank=True)
    estimated_hours = models.DecimalField(max_digits=6, decimal_places=1, null=True, blank=True)
    order = models.PositiveIntegerField(default=0)  # For Kanban ordering
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    is_deleted = models.BooleanField(default=False)
    deleted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['order', '-created_at']
        verbose_name = 'Task'
        verbose_name_plural = 'Tasks'

    def __str__(self):
        return self.title

    def soft_delete(self):
        self.is_deleted = True
        self.deleted_at = timezone.now()
        self.save()

    def restore(self):
        self.is_deleted = False
        self.deleted_at = None
        self.save()

    @property
    def is_overdue(self):
        if self.due_date:
            return self.due_date < timezone.now().date() and self.status != 'completed'
        return False

    @property
    def subtask_progress(self):
        """Return (completed, total) subtask counts."""
        total = self.subtasks.count()
        if total == 0:
            return 0, 0
        completed = self.subtasks.filter(is_completed=True).count()
        return completed, total

    @property
    def subtask_percentage(self):
        completed, total = self.subtask_progress
        if total == 0:
            return 0
        return int((completed / total) * 100)

    def get_status_color(self):
        colors = {
            'todo': '#94a3b8',
            'in_progress': '#3b82f6',
            'in_review': '#f59e0b',
            'completed': '#22c55e',
        }
        return colors.get(self.status, '#94a3b8')

    def get_priority_color(self):
        colors = {
            'low': '#22c55e',
            'medium': '#f59e0b',
            'high': '#ef4444',
            'urgent': '#7c3aed',
        }
        return colors.get(self.priority, '#94a3b8')


class Subtask(models.Model):
    """Nested checklist item under a parent task."""

    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name='subtasks')
    title = models.CharField(max_length=300)
    is_completed = models.BooleanField(default=False)
    completed_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    order = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['order', 'created_at']
        verbose_name = 'Subtask'
        verbose_name_plural = 'Subtasks'

    def __str__(self):
        return f'[{self.task.title}] {self.title}'

    def toggle(self, user):
        """Toggle completion state and record who completed it."""
        self.is_completed = not self.is_completed
        if self.is_completed:
            self.completed_by = user
            self.completed_at = timezone.now()
        else:
            self.completed_by = None
            self.completed_at = None
        self.save()


class TaskComment(models.Model):
    """Threaded discussion comment on a task."""

    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name='comments')
    author = models.ForeignKey(User, on_delete=models.CASCADE, related_name='task_comments')
    content = models.TextField()
    parent = models.ForeignKey('self', on_delete=models.CASCADE, null=True, blank=True, related_name='replies')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    is_edited = models.BooleanField(default=False)

    class Meta:
        ordering = ['created_at']
        verbose_name = 'Task Comment'
        verbose_name_plural = 'Task Comments'

    def __str__(self):
        return f'{self.author.username} on {self.task.title}'


def task_attachment_upload_path(instance, filename):
    """Windows-safe upload path using pathlib-compatible logic."""
    import os
    ext = os.path.splitext(filename)[1].lower()
    return f'attachments/task_{instance.task_id}/{filename}'


class TaskAttachment(models.Model):
    """File attachment (image, PDF, doc) associated with a task."""

    FILE_TYPE_CHOICES = [
        ('image', 'Image'),
        ('pdf', 'PDF'),
        ('document', 'Document'),
        ('other', 'Other'),
    ]

    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name='attachments')
    uploaded_by = models.ForeignKey(User, on_delete=models.CASCADE)
    file = models.FileField(upload_to=task_attachment_upload_path)
    original_name = models.CharField(max_length=255)
    file_type = models.CharField(max_length=20, choices=FILE_TYPE_CHOICES, default='other')
    file_size = models.PositiveIntegerField(default=0)  # bytes
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-uploaded_at']
        verbose_name = 'Task Attachment'
        verbose_name_plural = 'Task Attachments'

    def __str__(self):
        return self.original_name

    @property
    def file_size_display(self):
        """Human-readable file size."""
        size = self.file_size
        for unit in ['B', 'KB', 'MB', 'GB']:
            if size < 1024:
                return f'{size:.1f} {unit}'
            size /= 1024
        return f'{size:.1f} TB'

    def detect_file_type(self):
        """Set file_type based on extension."""
        import os
        ext = os.path.splitext(self.original_name)[1].lower()
        image_exts = ['.jpg', '.jpeg', '.png', '.gif', '.webp', '.svg']
        pdf_exts = ['.pdf']
        doc_exts = ['.doc', '.docx', '.xls', '.xlsx', '.ppt', '.pptx', '.txt', '.csv']
        if ext in image_exts:
            self.file_type = 'image'
        elif ext in pdf_exts:
            self.file_type = 'pdf'
        elif ext in doc_exts:
            self.file_type = 'document'
        else:
            self.file_type = 'other'
