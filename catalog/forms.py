from django import forms

from .models import Hall


class WeddingNeedsForm(forms.Form):
    city = forms.ChoiceField(
        label="شهر برگزاری",
        choices=[],
    )

    guest_count = forms.IntegerField(
        label="تعداد مهمان",
        min_value=1,
        max_value=100000,
    )

    total_budget = forms.DecimalField(
        label="بودجه کل تالار و آرایشگاه",
        min_value=1,
        max_digits=18,
        decimal_places=0,
        help_text="با همان واحد قیمت‌های ثبت‌شده در سایت وارد کن.",
    )

    require_parking = forms.BooleanField(
        label="پارکینگ داشته باشد",
        required=False,
    )

    require_open_space = forms.BooleanField(
        label="فضای باز داشته باشد",
        required=False,
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        cities = (
            Hall.objects.filter(is_active=True)
            .exclude(city="")
            .exclude(city__isnull=True)
            .order_by("city")
            .values_list("city", flat=True)
            .distinct()
        )

        self.fields["city"].choices = [
            ("", "شهر را انتخاب کن"),
            *[(city, city) for city in cities],
        ]