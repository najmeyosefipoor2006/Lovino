from django.contrib import admin

from .models import Conversation, Message, MessageFeedback


class MessageInline(admin.TabularInline):
    model = Message
    extra = 0
    readonly_fields = ("role", "content", "payload", "sequence", "created_at")
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Conversation)
class ConversationAdmin(admin.ModelAdmin):
    list_display = ("title", "created_at", "updated_at")
    readonly_fields = ("owner_key", "facts", "processing_token", "processing_started_at", "created_at", "updated_at")
    inlines = [MessageInline]

# Register your models here.
@admin.register(MessageFeedback)
class FeedbackAdmin(admin.ModelAdmin):
    list_display = ["message", "rating", "updated_at"]
    list_filter = ["rating"]
    search_fields = ["note", "message__content"]
    readonly_fields = ["message", "updated_at"]
