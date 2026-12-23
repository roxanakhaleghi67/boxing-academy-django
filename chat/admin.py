from django.contrib import admin

from .models import ChatMessage


@admin.register(ChatMessage)
class ChatMessageAdmin(admin.ModelAdmin):
    list_display = ("created_at", "role", "short_text", "session_key")
    list_filter = ("role", "created_at")
    search_fields = ("text", "session_key")
    date_hierarchy = "created_at"
    readonly_fields = ("session_key", "role", "text", "created_at")

    @admin.display(description="متن")
    def short_text(self, obj):
        return obj.text[:60]
