from django.conf import settings
from django.db import models
from django.db.models import F, Q
import uuid


class WeddingProfile(models.Model):
    class Style(models.TextChoices):
        MODERN = "modern", "مدرن"
        CLASSIC = "classic", "کلاسیک"
        LUXURY = "luxury", "لوکس"
        MINIMAL = "minimal", "مینیمال"
        TRADITIONAL = "traditional", "سنتی"
        RUSTIC = "rustic", "روستیک"
        OTHER = "other", "سایر"

    user = models.OneToOneField(          # ← اینجا اشتباه بود
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="wedding_profile",
        verbose_name="کاربر",
    )

    total_budget = models.PositiveBigIntegerField(
        null=True,
        blank=True,
        verbose_name="بودجه کل به تومان",
    )

    guest_count = models.PositiveIntegerField(
        null=True,
        blank=True,
        verbose_name="تعداد مهمان",
    )

    city = models.CharField(
        max_length=100,
        blank=True,
        verbose_name="شهر برگزاری",
    )

    wedding_date = models.DateField(
        null=True,
        blank=True,
        verbose_name="تاریخ عروسی",
    )

    style = models.CharField(
        max_length=30,
        choices=Style.choices,
        blank=True,
        verbose_name="سبک عروسی",
    )

    notes = models.TextField(
        blank=True,
        verbose_name="توضیحات تکمیلی",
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
        verbose_name = "پروفایل عروسی"
        verbose_name_plural = "پروفایل‌های عروسی"

    def __str__(self):
        return f"پروفایل عروسی {self.user}"


class WeddingBudget(models.Model):
    class Category(models.TextChoices):
        HALL = "hall", "تالار"
        CATERING = "catering", "پذیرایی"
        SALON = "salon", "آرایشگاه"
        DRESS = "dress", "لباس"
        PHOTOGRAPHY = "photography", "عکاسی"
        DECORATION = "decoration", "دکور"
        MUSIC = "music", "موسیقی"
        TRANSPORT = "transport", "حمل‌ونقل"
        OTHER = "other", "سایر"

    wedding = models.ForeignKey(
        WeddingProfile,
        on_delete=models.CASCADE,
        related_name="budgets",
        verbose_name="پروفایل عروسی",
    )

    category = models.CharField(
        max_length=30,
        choices=Category.choices,
        verbose_name="دسته‌بندی",
    )

    amount = models.PositiveBigIntegerField(
        verbose_name="مبلغ به تومان",
    )

    is_confirmed = models.BooleanField(
        default=False,
        verbose_name="تأییدشده توسط کاربر",
    )

    note = models.CharField(
        max_length=300,
        blank=True,
        verbose_name="یادداشت",
    )

    updated_at = models.DateTimeField(
        auto_now=True,
        verbose_name="آخرین به‌روزرسانی",
    )

    class Meta:
        verbose_name = "بودجه بخش"
        verbose_name_plural = "بودجه بخش‌ها"
        constraints = [
            models.UniqueConstraint(
                fields=["wedding", "category"],
                name="unique_budget_category_per_wedding",
            )
        ]

    def __str__(self):
        return f"{self.get_category_display()} - {self.amount:,} تومان"


class PlanningRecord(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner_key = models.CharField(max_length=80, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class PlanningTask(PlanningRecord):
    title = models.CharField(max_length=200)
    category = models.CharField(max_length=30, blank=True)
    status = models.CharField(max_length=10, choices=[("todo", "انجام‌نشده"), ("doing", "در حال انجام"), ("done", "انجام‌شده")], default="todo")
    due_date = models.DateField(null=True, blank=True)
    assignee = models.CharField(max_length=100, blank=True)
    note = models.TextField(blank=True)
    template_key = models.CharField(max_length=40, null=True, blank=True)

    class Meta:
        ordering = ["created_at"]
        constraints = [models.UniqueConstraint(fields=["owner_key", "template_key"], name="unique_owner_task_template")]
        verbose_name = "کار مراسم"
        verbose_name_plural = "کارهای مراسم"

    def __str__(self):
        return self.title


class WeddingGuest(PlanningRecord):
    name = models.CharField(max_length=150)
    group = models.CharField(max_length=100, blank=True)
    party_size = models.PositiveSmallIntegerField(default=1)
    rsvp = models.CharField(max_length=10, choices=[("pending", "منتظر پاسخ"), ("yes", "می‌آیند"), ("no", "نمی‌آیند")], default="pending")
    phone = models.CharField(max_length=30, blank=True)
    dietary = models.CharField(max_length=200, blank=True)
    table_label = models.CharField(max_length=50, blank=True)
    note = models.TextField(blank=True)

    class Meta:
        ordering = ["created_at"]
        constraints = [models.CheckConstraint(condition=Q(party_size__gte=1, party_size__lte=100), name="guest_party_size_range")]
        verbose_name = "مهمان مراسم"
        verbose_name_plural = "مهمان‌های مراسم"

    def __str__(self):
        return self.name


class WeddingExpense(PlanningRecord):
    title = models.CharField(max_length=200)
    category = models.CharField(max_length=30, blank=True)
    amount = models.PositiveBigIntegerField()
    paid = models.PositiveBigIntegerField(default=0)
    due_date = models.DateField(null=True, blank=True)
    vendor = models.CharField(max_length=200, blank=True)
    note = models.TextField(blank=True)
    source_package = models.ForeignKey("SavedPackage", null=True, blank=True, on_delete=models.SET_NULL)

    class Meta:
        ordering = ["created_at"]
        constraints = [models.CheckConstraint(condition=Q(paid__lte=F("amount")), name="expense_paid_within_amount"), models.UniqueConstraint(fields=["owner_key", "source_package", "category"], name="unique_package_expense_category")]
        verbose_name = "هزینه مراسم"
        verbose_name_plural = "هزینه‌های مراسم"

    def __str__(self):
        return self.title


class SavedPackage(PlanningRecord):
    title = models.CharField(max_length=150)
    snapshot = models.JSONField(default=dict)
    source_message = models.ForeignKey("ai_chat.Message", null=True, blank=True, on_delete=models.SET_NULL)
    source_variant = models.CharField(max_length=20, default="main")
    parent = models.ForeignKey("self", null=True, blank=True, on_delete=models.SET_NULL, related_name="versions")
    version = models.PositiveIntegerField(default=1)
    preferred = models.BooleanField(default=False)

    class Meta:
        ordering = ["-created_at"]
        constraints = [models.UniqueConstraint(fields=["owner_key", "source_message", "source_variant"], name="unique_owner_saved_variant")]
        verbose_name = "پکیج ذخیره‌شده"
        verbose_name_plural = "پکیج‌های ذخیره‌شده"

    def __str__(self):
        return self.title


class EconomyPlan(models.Model):
    owner_key = models.CharField(max_length=80, unique=True)
    preferences = models.JSONField(default=dict)
    result = models.JSONField(default=dict)
    saved_package = models.ForeignKey(SavedPackage, null=True, blank=True, on_delete=models.SET_NULL)
    updated_at = models.DateTimeField(auto_now=True)
