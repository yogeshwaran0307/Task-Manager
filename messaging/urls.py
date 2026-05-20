from django.urls import path
from . import views

urlpatterns = [
    path('', views.inbox_view, name='inbox'),
    path('dm/<int:user_id>/', views.conversation_view, name='conversation'),
    path('channel/<int:channel_id>/', views.channel_view, name='channel'),
    path('channel/create/', views.create_channel_view, name='create_channel'),
]
