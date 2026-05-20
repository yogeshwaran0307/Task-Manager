from django.urls import path
from . import views

urlpatterns = [
    path('', views.dashboard_view, name='dashboard'),
    path('projects/', views.project_list_view, name='project_list'),
    path('projects/create/', views.project_create_view, name='project_create'),
    path('projects/<int:pk>/', views.project_detail_view, name='project_detail'),
    path('projects/<int:pk>/edit/', views.project_edit_view, name='project_edit'),
    path('projects/<int:pk>/delete/', views.project_delete_view, name='project_delete'),
    path('projects/<int:pk>/kanban/', views.kanban_view, name='kanban'),
    path('projects/kanban/update/', views.kanban_update_task, name='kanban_update'),
    path('recycle-bin/', views.recycle_bin_view, name='recycle_bin'),
    path('recycle-bin/projects/<int:pk>/restore/', views.restore_project, name='restore_project'),
    path('recycle-bin/projects/<int:pk>/purge/', views.purge_project, name='purge_project'),
    path('analytics/', views.analytics_view, name='analytics'),
]
