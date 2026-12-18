from django.db import models


class AssistantMemory(models.Model):
    owner_key = models.CharField(max_length=80, unique=True, editable=False)
    facts = models.JSONField(default=dict, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "حافظه مشاور"
        verbose_name_plural = "حافظه‌های مشاور"
