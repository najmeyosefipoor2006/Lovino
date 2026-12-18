from django.urls import path

from . import views


app_name = "ai_chat"

urlpatterns = [
    path("", views.chat, name="chat"),
    path("clear/", views.clear_chat, name="clear_chat"),
    path("api/conversations/", views.conversations, name="conversations"),
    path("api/conversations/<uuid:conversation_id>/", views.conversation_detail, name="conversation_detail"),
    path("api/conversations/<uuid:conversation_id>/messages/", views.send_message, name="send_message"),
    path("api/conversations/<uuid:conversation_id>/export/", views.export_conversation, name="export"),
    path("api/memory/forget/", views.forget_memory, name="forget_memory"),
    path("api/messages/<uuid:message_id>/", views.message_action, name="message_action"),
]
