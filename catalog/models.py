# models.py — Django 5.2 / Python 3.12
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.conf import settings


class Service(models.Model):
    class ServiceType(models.TextChoices):
        HALL = "hall", "تالار"
        BEAUTY_SALON = "beauty_salon", "آرایشگاه‌ها"
        DRESS = "dress", "لباس عروس"
        PHOTOGRAPHER = "photographer", "عکاس"
        DECORATION = "decoration", "دکوراسیون"
        MUSIC = "music", "موسیقی"
        TRANSPORT = "transport", "ماشین و حمل‌ونقل"
        CAKE = "cake", "کیک و شیرینی"
        INVITATION = "invitation", "کارت دعوت"
        CATERING = "catering", "پذیرایی"
        OTHER = "other", "سایر"

    class PricingMode(models.TextChoices):
        AUTO = "auto", "خودکار: تالار ورودی + مهمان، سایر خدمات قیمت پایه"
        FIXED = "fixed", "مبلغ ثابت پکیج"
        PER_GUEST = "per_guest", "فقط به ازای مهمان"
        BASE_PLUS_GUEST = "base_plus_guest", "ورودی + مبلغ به ازای مهمان"

    class Tier(models.TextChoices):
        ECONOMY = "economy", "اقتصادی"
        STANDARD = "standard", "استاندارد"
        PREMIUM = "premium", "ویژه"

    dataset_id = models.PositiveIntegerField(
        null=True, blank=True, unique=True,
        verbose_name="شناسه در فایل داده (PK دیتابیس نیست)",
    )
    name = models.CharField(max_length=200, verbose_name="نام")
    service_type = models.CharField(
        max_length=30, choices=ServiceType.choices, verbose_name="نوع سرویس"
    )
    city = models.CharField(max_length=100, db_index=True, verbose_name="شهر")
    address = models.TextField(blank=True, verbose_name="آدرس")
    phone = models.CharField(max_length=30, blank=True, verbose_name="تلفن")
    description = models.TextField(blank=True, verbose_name="توضیحات")
    base_price = models.PositiveBigIntegerField(
        null=True, blank=True, validators=[MinValueValidator(0)],
        verbose_name="قیمت پایه",
    )
    price_per_guest = models.PositiveBigIntegerField(
        null=True, blank=True, validators=[MinValueValidator(0)],
        verbose_name="قیمت به ازای هر نفر",
    )
    style = models.CharField(max_length=100, blank=True, verbose_name="سبک")
    pricing_mode = models.CharField(max_length=20, choices=PricingMode.choices, default=PricingMode.AUTO, verbose_name="روش محاسبه قیمت")
    tier = models.CharField(max_length=15, choices=Tier.choices, default=Tier.STANDARD, verbose_name="سطح پکیج")
    website_url = models.URLField(blank=True, verbose_name="وب‌سایت")
    instagram_url = models.URLField(blank=True, verbose_name="اینستاگرام")
    last_price_checked_at = models.DateField(
        null=True, blank=True, verbose_name="آخرین بررسی قیمت"
    )
    is_active = models.BooleanField(default=True, db_index=True, verbose_name="فعال")
    is_demo = models.BooleanField(default=False, verbose_name="نمایشی")
    source_data = models.JSONField(
        default=dict, blank=True, verbose_name="رکورد خام اصلی (بدون تغییر)"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["city", "name"]
        indexes = [
            models.Index(fields=["service_type", "city", "is_active"]),
        ]
        verbose_name = "سرویس"
        verbose_name_plural = "سرویس‌ها"

    def __str__(self):
        return self.name


class Hall(Service):
    min_capacity = models.PositiveIntegerField(
        null=True, blank=True, verbose_name="حداقل ظرفیت"
    )
    max_capacity = models.PositiveIntegerField(
        null=True, blank=True, verbose_name="حداکثر ظرفیت"
    )
    has_parking = models.BooleanField(default=False, verbose_name="پارکینگ")
    has_ceremony_hall = models.BooleanField(default=False, verbose_name="سالن مراسم")
    has_open_space = models.BooleanField(default=False, verbose_name="فضای باز")
    event_license = models.BooleanField(
        default=None, null=True, blank=True, verbose_name="مجوز برگزاری"
    )

    class Meta:
        verbose_name = "تالار"
        verbose_name_plural = "تالارها"

    def clean(self):
        if (
            self.min_capacity is not None
            and self.max_capacity is not None
            and self.min_capacity > self.max_capacity
        ):
            raise ValidationError(
                {"min_capacity": "حداقل ظرفیت نمی‌تواند از حداکثر ظرفیت بیشتر باشد."}
            )

    def save(self, *args, **kwargs):
        self.service_type = Service.ServiceType.HALL
        self.full_clean()
        super().save(*args, **kwargs)


class BeautySalon(Service):
    class Gender(models.TextChoices):
        WOMEN = "women", "بانوان"
        MEN = "men", "آقایان"
        BOTH = "both", "هر دو"

    gender = models.CharField(
        max_length=10, choices=Gender.choices,
        null=True, blank=True, default=None, verbose_name="پذیرش",
    )
    min_capacity = models.PositiveIntegerField(
        null=True, blank=True, verbose_name="حداقل ظرفیت"
    )
    max_capacity = models.PositiveIntegerField(
        null=True, blank=True, verbose_name="حداکثر ظرفیت"
    )
    has_bridal_room = models.BooleanField(
        default=None, null=True, blank=True, verbose_name="اتاق عروس"
    )
    offers_makeup = models.BooleanField(
        default=None, null=True, blank=True, verbose_name="خدمات میکاپ"
    )
    offers_hair_styling = models.BooleanField(
        default=None, null=True, blank=True, verbose_name="خدمات مو"
    )
    has_parking = models.BooleanField(
        default=None, null=True, blank=True, verbose_name="پارکینگ"
    )
    has_open_space = models.BooleanField(
        default=None, null=True, blank=True, verbose_name="فضای باز"
    )
    event_license = models.BooleanField(
        default=None, null=True, blank=True, verbose_name="مجوز برگزاری"
    )

    class Meta:
        verbose_name = "آرایشگاه"
        verbose_name_plural = "آرایشگاه‌ها"

    def clean(self):
        if (
            self.min_capacity is not None
            and self.max_capacity is not None
            and self.min_capacity > self.max_capacity
        ):
            raise ValidationError(
                {"min_capacity": "حداقل ظرفیت نمی‌تواند از حداکثر ظرفیت بیشتر باشد."}
            )

    def save(self, *args, **kwargs):
        self.service_type = Service.ServiceType.BEAUTY_SALON
        self.full_clean()
        super().save(*args, **kwargs)
        
class WeddingPlan(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="wedding_plans",
        verbose_name="کاربر",
    )

    hall = models.ForeignKey(
        "Hall",
        on_delete=models.PROTECT,
        related_name="wedding_plans",
        verbose_name="تالار",
    )

    salon = models.ForeignKey(
        "BeautySalon",
        on_delete=models.PROTECT,
        related_name="wedding_plans",
        verbose_name="آرایشگاه",
    )

    guest_count = models.PositiveIntegerField(
        verbose_name="تعداد مهمان",
    )

    total_budget = models.DecimalField(
        max_digits=20,
        decimal_places=0,
        verbose_name="بودجه کل",
    )

    hall_cost = models.DecimalField(
        max_digits=20,
        decimal_places=0,
        verbose_name="هزینه تالار هنگام ذخیره",
    )

    salon_cost = models.DecimalField(
        max_digits=20,
        decimal_places=0,
        verbose_name="هزینه آرایشگاه هنگام ذخیره",
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name="زمان ثبت",
    )

    class Meta:
        ordering = ["-created_at", "-pk"]
        verbose_name = "برنامه عروسی"
        verbose_name_plural = "برنامه‌های عروسی"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(guest_count__gte=1),
                name="wplan_guests_positive",
            ),
            models.CheckConstraint(
                condition=models.Q(total_budget__gt=0),
                name="wplan_budget_positive",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(hall_cost__gte=0)
                    & models.Q(salon_cost__gte=0)
                ),
                name="wplan_costs_nonnegative",
            ),
            models.CheckConstraint(
                condition=models.Q(
                    total_budget__gte=(
                        models.F("hall_cost") + models.F("salon_cost")
                    )
                ),
                name="wplan_within_budget",
            ),
        ]

    @property
    def estimated_cost(self):
        return self.hall_cost + self.salon_cost

    @property
    def remaining_budget(self):
        return self.total_budget - self.estimated_cost

    def __str__(self):
        return f"برنامه {self.pk} | {self.hall} + {self.salon}"
