"""Validate dashboard input independently of the language model."""
import re
from datetime import date
import jdatetime
from django import forms
from ai_chat.budget import FA_LABELS, MAX_BUDGET, MAX_GUESTS
from ai_chat.extractors import normalize_numbers
from .models import PlanningTask, WeddingExpense, WeddingGuest


class CeremonyDateField(forms.Field):
    def to_python(self, value):
        if value in self.empty_values:
            return None
        if isinstance(value, date):
            return value
        parts = re.fullmatch(r"(\d{4})[/-](\d{1,2})[/-](\d{1,2})", normalize_numbers(str(value)).strip())
        try:
            if not parts:
                raise ValueError
            year, month, day = map(int, parts.groups())
            return jdatetime.date(year, month, day).togregorian() if year < 1700 else date(year, month, day)
        except (ValueError, OverflowError):
            raise forms.ValidationError("تاریخ معتبر شمسی (۱۴۰۶/۰۲/۲۰) یا میلادی (2027-05-10) بنویس.")


class PersianIntegerField(forms.IntegerField):
    def to_python(self, value):
        if isinstance(value, bool):
            raise forms.ValidationError("عدد صحیح وارد کن.")
        if isinstance(value, str):
            value = normalize_numbers(value).replace(",", "").replace("٬", "")
        return super().to_python(value)


class ProfileForm(forms.Form):
    budget = PersianIntegerField(required=False, min_value=1, max_value=MAX_BUDGET)
    guest_count = PersianIntegerField(required=False, min_value=1, max_value=MAX_GUESTS)
    city = forms.CharField(required=False, max_length=100)
    style = forms.CharField(required=False, max_length=100)
    wedding_date = CeremonyDateField(required=False)
    require_parking = forms.BooleanField(required=False)
    require_open_space = forms.BooleanField(required=False)
    notes = forms.CharField(required=False, max_length=10000)
    priorities = forms.MultipleChoiceField(required=False, choices=list(FA_LABELS.items())[:9])
    excluded_categories = forms.MultipleChoiceField(required=False, choices=[(key, label) for key, label in list(FA_LABELS.items())[:9] if key != "hall"])


class TaskForm(forms.ModelForm):
    due_date = CeremonyDateField(required=False)
    note = forms.CharField(required=False, max_length=4000)
    category = forms.ChoiceField(required=False, choices=[("", "بدون دسته")] + list(FA_LABELS.items()))

    class Meta:
        model = PlanningTask
        fields = ["title", "category", "status", "due_date", "assignee", "note"]


class GuestForm(forms.ModelForm):
    party_size = PersianIntegerField(min_value=1, max_value=100)
    note = forms.CharField(required=False, max_length=4000)

    class Meta:
        model = WeddingGuest
        fields = ["name", "group", "party_size", "rsvp", "phone", "dietary", "table_label", "note"]


class ExpenseForm(forms.ModelForm):
    amount = PersianIntegerField(min_value=0, max_value=MAX_BUDGET)
    paid = PersianIntegerField(min_value=0, max_value=MAX_BUDGET)
    due_date = CeremonyDateField(required=False)
    note = forms.CharField(required=False, max_length=4000)
    category = forms.ChoiceField(required=False, choices=[("", "بدون دسته")] + list(FA_LABELS.items()))

    class Meta:
        model = WeddingExpense
        fields = ["title", "category", "amount", "paid", "due_date", "vendor", "note"]

    def clean(self):
        data = super().clean()
        if data.get("paid", 0) > data.get("amount", 0):
            self.add_error("paid", "پرداخت‌شده نمی‌تونه بیشتر از هزینه کل باشه.")
        return data


class EconomyForm(forms.Form):
    budget = PersianIntegerField(min_value=1, max_value=MAX_BUDGET)
    guest_count = PersianIntegerField(min_value=1, max_value=MAX_GUESTS)
    city = forms.CharField(max_length=100)
    target_percent = PersianIntegerField(min_value=0, max_value=40, required=False)
    fewer_guests = PersianIntegerField(min_value=0, max_value=MAX_GUESTS, required=False)
    protected = forms.MultipleChoiceField(required=False, choices=list(FA_LABELS.items())[:9])
    excluded = forms.MultipleChoiceField(required=False, choices=[(key, label) for key, label in list(FA_LABELS.items())[:9] if key != "hall"])

    def clean(self):
        data = super().clean()
        if data.get("fewer_guests", 0) and data.get("fewer_guests", 0) >= data.get("guest_count", 0):
            self.add_error("fewer_guests", "حداقل یک مهمان باید باقی بماند.")
        if set(data.get("protected", [])) & set(data.get("excluded", [])):
            self.add_error("excluded", "یک دسته نمی‌تواند هم مهم و هم حذف‌شده باشد.")
        if len(data.get("protected", [])) > 3:
            self.add_error("protected", "تا سه دسته مهم‌تر را انتخاب کن.")
        return data
