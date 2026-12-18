from django.conf import settings
from django.db import models


class UserProfile(models.Model):
    class Gender(models.TextChoices):
        BRIDE = "bride", "عروس"
        GROOM = "groom", "داماد"
        COUPLE = "couple", "زوج"

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="profile",
        verbose_name="کاربر",
    )

    display_name = models.CharField(
        max_length=120,
        blank=True,
        verbose_name="نام نمایشی",
    )

    gender = models.CharField(
        max_length=20,
        choices=Gender.choices,
        blank=True,
        verbose_name="نوع کاربر",
    )

    phone = models.CharField(
        max_length=20,
        blank=True,
        verbose_name="شماره تماس",
    )

    city = models.CharField(
        max_length=100,
        blank=True,
        verbose_name="شهر",
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name="تاریخ ایجاد",
    )

    updated_at = models.DateTimeField(
        auto_now=True,
        verbose_name="آخرین به‌روزرسانی",
    )

    class Meta:
        verbose_name = "پروفایل کاربر"
        verbose_name_plural = "پروفایل‌های کاربران"

    def __str__(self):
        return self.display_name or self.user.username