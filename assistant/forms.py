from django import forms


class WeddingAssistantForm(forms.Form):
    message = forms.CharField(
        label="درخواست شما",
        min_length=10,
        max_length=2000,
        widget=forms.Textarea(
            attrs={
                "rows": 5,
                "placeholder": (
                    "مثلاً: برای ۲۰۰ مهمان در تهران تالار می‌خواهم؛ "
                    "بودجه تالار ۱۵۰ میلیون تومان است و پارکینگ لازم دارم."
                ),
            }
        ),
        error_messages={
            "required": "لطفاً درخواست خود را بنویسید.",
            "min_length": "درخواست را حداقل در ۱۰ کاراکتر توضیح دهید.",
            "max_length": "درخواست نباید بیشتر از ۲۰۰۰ کاراکتر باشد.",
        },
    )