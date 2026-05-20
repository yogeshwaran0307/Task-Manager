from django.urls import path
from . import views

urlpatterns = [
    path('my/', views.my_tasks_view, name='my_tasks'),
    path('create/<int:project_pk>/', views.task_create_view, name='task_create'),
    path('<int:pk>/', views.task_detail_view, name='task_detail'),
    path('<int:pk>/edit/', views.task_edit_view, name='task_edit'),
    path('<int:pk>/delete/', views.task_delete_view, name='task_delete'),
    path('<int:pk>/restore/', views.restore_task, name='restore_task'),
    path('<int:pk>/purge/', views.purge_task, name='purge_task'),
    # Subtask API
    path('<int:task_pk>/subtasks/create/', views.subtask_create, name='subtask_create'),
    path('subtasks/<int:pk>/toggle/', views.subtask_toggle, name='subtask_toggle'),
    path('subtasks/<int:pk>/delete/', views.subtask_delete, name='subtask_delete'),
    # Attachments
    path('<int:task_pk>/attachments/upload/', views.upload_attachment, name='upload_attachment'),
    path('attachments/<int:pk>/delete/', views.delete_attachment, name='delete_attachment'),
]
