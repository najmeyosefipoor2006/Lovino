from django.urls import path
from django.views.generic import RedirectView

from . import views


app_name = "assistant"

urlpatterns = [
    path("", RedirectView.as_view(pattern_name="ai_chat:chat", permanent=False), name="wedding_assistant"),
]
