from django.contrib import admin

from .models import BeautySalon, Hall, Service


class BaseServiceAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "city",
        "base_price",
        "is_active",
        "is_demo",
    )
    list_filter = ("city", "is_active", "is_demo")
    search_fields = ("name", "city", "address", "phone")
    list_per_page = 25

    readonly_fields = (
        "dataset_id",
        "source_data",
        "created_at",
        "updated_at",
    )


@admin.register(Service)
class ServiceAdmin(BaseServiceAdmin):
    list_display = (
        "name",
        "service_type",
        "base_price",
        "is_active",
        "is_demo",
    )
    list_filter = (
        "service_type",
        "city",
        "is_active",
        "is_demo",
    )

    def get_queryset(self, request):
        return super().get_queryset(request).exclude(service_type__in=["hall", "beauty_salon"])

    def formfield_for_choice_field(self, db_field, request, **kwargs):
        if db_field.name == "service_type":
            kwargs["choices"] = [choice for choice in Service.ServiceType.choices if choice[0] not in {"hall", "beauty_salon"}]
        return super().formfield_for_choice_field(db_field, request, **kwargs)


@admin.register(Hall)
class HallAdmin(BaseServiceAdmin):
    list_display = (
        "name",
        "city",
        "min_capacity",
        "max_capacity",
        "price_per_guest",
        "is_active",
    )
    list_filter = (
        "city",
        "has_parking",
        "has_open_space",
        "is_active",
        "is_demo",
    )
    exclude = ("service_type",)


@admin.register(BeautySalon)
class BeautySalonAdmin(BaseServiceAdmin):
    list_display = (
        "name",
        "city",
        "gender",
        "price_per_guest",
        "is_active",
        "is_demo",
    )
    list_filter = (
        "city",
        "gender",
        "is_active",
        "is_demo",
    )
    exclude = ("service_type",)


admin.site.site_header = "مدیریت برنامه‌ریز عروسی"
admin.site.site_title = "پنل مدیریت"
admin.site.index_title = "مدیریت خدمات"
