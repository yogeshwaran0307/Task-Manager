from django.contrib import admin
from .models import Project, ProjectMember

class ProjectMemberInline(admin.TabularInline):
    model = ProjectMember
    extra = 1

@admin.register(Project)
class ProjectAdmin(admin.ModelAdmin):
    list_display = ('name', 'owner', 'status', 'priority', 'due_date', 'is_deleted')
    list_filter = ('status', 'priority', 'is_deleted')
    search_fields = ('name', 'description')
    inlines = [ProjectMemberInline]
