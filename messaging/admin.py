from django.contrib import admin
from .models import DirectMessage, TeamChannel, ChannelMessage

@admin.register(DirectMessage)
class DirectMessageAdmin(admin.ModelAdmin):
    list_display = ('sender', 'recipient', 'is_read', 'created_at')

@admin.register(TeamChannel)
class TeamChannelAdmin(admin.ModelAdmin):
    list_display = ('name', 'created_by', 'created_at')

@admin.register(ChannelMessage)
class ChannelMessageAdmin(admin.ModelAdmin):
    list_display = ('channel', 'author', 'created_at')
