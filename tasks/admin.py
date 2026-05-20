from django.contrib import admin
from .models import Task, Subtask, TaskComment, TaskAttachment

class SubtaskInline(admin.TabularInline):
    model = Subtask
    extra = 1

@admin.register(Task)
class TaskAdmin(admin.ModelAdmin):
    list_display = ('title', 'project', 'status', 'priority', 'due_date', 'is_deleted')
    list_filter = ('status', 'priority', 'is_deleted')
    search_fields = ('title', 'description')
    inlines = [SubtaskInline]

@admin.register(TaskComment)
class TaskCommentAdmin(admin.ModelAdmin):
    list_display = ('task', 'author', 'created_at')

@admin.register(TaskAttachment)
class TaskAttachmentAdmin(admin.ModelAdmin):
    list_display = ('original_name', 'task', 'uploaded_by', 'file_type', 'uploaded_at')
