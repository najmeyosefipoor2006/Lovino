import uuid

from django.db import models


class Conversation(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner_key = models.CharField(max_length=80, db_index=True, editable=False)
    title = models.CharField(max_length=120, default="گفتگوی تازه")
    facts = models.JSONField(default=dict, blank=True)
    pending_field = models.CharField(max_length=30, blank=True)
    context_start_sequence = models.PositiveIntegerField(default=0)
    processing_token = models.UUIDField(null=True, blank=True, editable=False)
    processing_started_at = models.DateTimeField(null=True, blank=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at", "-created_at"]
        verbose_name = "گفتگو"
        verbose_name_plural = "گفتگوها"

    def __str__(self):
        return self.title


class Message(models.Model):
    class Role(models.TextChoices):
        USER = "user", "کاربر"
        ASSISTANT = "assistant", "مشاور"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name="messages")
    role = models.CharField(max_length=12, choices=Role.choices)
    content = models.TextField()
    payload = models.JSONField(default=dict, blank=True)
    client_id = models.UUIDField(null=True, blank=True, editable=False)
    sequence = models.PositiveIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["sequence"]
        constraints = [
            models.UniqueConstraint(fields=["conversation", "client_id"], name="chat_unique_request"),
            models.UniqueConstraint(fields=["conversation", "sequence"], name="chat_unique_sequence"),
        ]
        verbose_name = "پیام"
        verbose_name_plural = "پیام‌ها"


class MessageFeedback(models.Model):
    message = models.OneToOneField(Message, on_delete=models.CASCADE, related_name="feedback")
    rating = models.CharField(max_length=10, choices=[("helpful", "مفید"), ("unhelpful", "نیاز به بهبود")])
    note = models.CharField(max_length=1000, blank=True)
    updated_at = models.DateTimeField(auto_now=True)
