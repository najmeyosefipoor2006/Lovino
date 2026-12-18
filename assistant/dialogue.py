import re
from decimal import Decimal, InvalidOperation

from .extractors import extract_wedding_needs, normalize_text


QUESTIONS = {
    "city": "مراسم را در کدام شهر برگزار می‌کنید؟",
    "guest_count": "حدوداً چند مهمان دارید؟",
    "total_budget": (
        "بودجه کل مراسم چقدر است؟ "
        "مثلاً بنویسید «۳۰۰ میلیون تومان»."
    ),
    "style": (
        "چه سبکی می‌پسندید؟ ساده، کلاسیک، مدرن یا باغی؟ "
        "اگر ترجیحی ندارید، بگویید «فرقی ندارد»."
    ),
    "require_parking": "داشتن پارکینگ برای تالار الزامی است؟",
    "require_open_space": "داشتن فضای باز برای تالار الزامی است؟",
}

LABELS = {
    "city": "شهر",
    "guest_count": "تعداد مهمان",
    "total_budget": "بودجه کل",
    "style": "سبک مراسم",
    "require_parking": "الزام پارکینگ",
    "require_open_space": "الزام فضای باز",
}

REQUIRED_FIELDS = ("city", "guest_count", "total_budget")

YES_ANSWERS = {"بله", "آره", "اره", "حتما", "حتماً", "لازم است"}
NO_ANSWERS = {"نه", "خیر", "لازم نیست", "مهم نیست", "فرقی ندارد"}


def empty_state():
    return {
        "needs": {},
        "pending_field": "city",
        "history": [],
    }


def clean_value(field, value, cities):
    if field == "city":
        if value not in cities:
            raise ValueError(
                "لطفاً یکی از شهرهای موجود در کاتالوگ را انتخاب کنید."
            )
        return value

    if field in {"guest_count", "total_budget"}:
        if isinstance(value, bool):
            raise ValueError("مقدار عددی معتبر نیست.")

        try:
            number = Decimal(str(value))
        except (InvalidOperation, TypeError, ValueError):
            raise ValueError("مقدار عددی معتبر نیست.")

        if (
            not number.is_finite()
            or number <= 0
            or number != number.to_integral_value()
        ):
            raise ValueError("لطفاً یک عدد صحیح و مثبت وارد کنید.")

        if field == "guest_count":
            if number > 100000:
                raise ValueError("تعداد مهمان نباید بیشتر از ۱۰۰۰۰۰ باشد.")
            return int(number)

        # ذخیره مبلغ به شکل رشته برای سازگاری با JSON.
        return format(number, "f")

    if field in {"require_parking", "require_open_space"}:
        if not isinstance(value, bool):
            raise ValueError("لطفاً بله یا خیر پاسخ دهید.")
        return value

    if field == "style":
        if value not in {"ساده", "کلاسیک", "مدرن", "باغی", "بدون ترجیح"}:
            raise ValueError("سبک انتخاب‌شده معتبر نیست.")
        return value

    raise ValueError("فیلد ناشناخته است.")


def process_message(state, message, cities):
    # کپی وضعیت؛ شیء ورودی را تغییر نمی‌دهیم.
    needs = dict(state.get("needs", {}))
    history = list(state.get("history", []))
    pending = state.get("pending_field")

    text = normalize_text(message)
    short_answer = text.strip(" .،!؟?")

    # پشتیبانی از چند عبارت رایج برای تغییر بودجه.
    extraction_text = re.sub(
        r"(?<!\w)(?:بودجه\s*(?:ام|مون)|بودجه من|بودجه ما)"
        r"\s*(?:شد|شده|است)?\s*",
        "بودجه کل ",
        text,
    )
    extraction_text = re.sub(
        r"(بودجه کل|کل بودجه)\s*(?:شد|شده|است)\s*",
        r"\1 ",
        extraction_text,
    )

    updates, extractor_notes = extract_wedding_needs(
        extraction_text,
        cities=cities,
    )

    # پاسخ کوتاه فقط در زمینه سؤال قبلی تفسیر می‌شود.
    if pending == "guest_count" and re.fullmatch(r"\d+", short_answer):
        updates["guest_count"] = int(short_answer)

    if pending == "total_budget" and "total_budget" not in updates:
        amount_pattern = (
            r"\d+(?:\.\d+)?\s*"
            r"(?:هزار|میلیون|میلیارد)?\s*"
            r"(?:تومان|تومن|ریال)"
        )
        if re.fullmatch(amount_pattern, short_answer):
            amount_updates, _ = extract_wedding_needs(
                f"بودجه کل {short_answer}",
                cities=cities,
            )
            updates.update(amount_updates)

    if pending in {"require_parking", "require_open_space"}:
        if short_answer in YES_ANSWERS:
            updates[pending] = True
        elif short_answer in NO_ANSWERS:
            updates[pending] = False

    styles = [
        style
        for style in ("ساده", "کلاسیک", "مدرن", "باغی")
        if re.search(rf"(?<!\w){style}(?!\w)", text)
    ]

    if len(styles) == 1:
        # موارد منفی مثل «مدرن نمی‌خوام» را مثبت ثبت نمی‌کنیم.
        if not re.search(r"نمی|نباش|نیست|نه", text):
            updates["style"] = styles[0]

    if pending == "style" and short_answer in {"فرقی ندارد", "مهم نیست"}:
        updates["style"] = "بدون ترجیح"

    changes = []
    errors = []

    for field, value in updates.items():
        if field not in QUESTIONS:
            continue

        try:
            cleaned = clean_value(field, value, cities)
        except ValueError as exc:
            errors.append(f"{LABELS[field]}: {exc}")
            continue

        if field not in needs or needs[field] != cleaned:
            needs[field] = cleaned
            changes.append(LABELS[field])

    # پیام‌های «شهر پیدا نشد» برای هر نوبت لازم نیستند:
    # ممکن است شهر از قبل در حافظه موجود باشد.
    useful_notes = [
        note
        for note in extractor_notes
        if (
            note.startswith("چند ")
            or "واضح نبود" in note
            or "باید مبلغ" in note
        )
    ]

    next_field = next(
        (field for field in QUESTIONS if field not in needs),
        None,
    )

    reply_parts = []

    if changes:
        reply_parts.append(
            "اطلاعات به‌روز شد: " + "، ".join(changes) + "."
        )
    elif updates and not errors:
        reply_parts.append("این اطلاعات از قبل ثبت شده بود.")
    else:
        reply_parts.append(
            "تغییر مشخصی ثبت نکردم؛ اطلاعات قبلی شما حفظ شده است."
        )

    reply_parts.extend(errors)
    reply_parts.extend(useful_notes)

    ready = all(field in needs for field in REQUIRED_FIELDS)

    if next_field:
        if ready:
            reply_parts.append(
                "اطلاعات ضروری برای جستجو آماده است؛ "
                "برای شخصی‌سازی بیشتر یک سؤال دارم."
            )
        reply_parts.append(QUESTIONS[next_field])
    else:
        reply_parts.append(
            "اطلاعات اولیه کامل است. "
            "می‌توانید فرم پایین را بررسی و خدمات را جستجو کنید، "
            "یا شرایط جدیدتان را در پیام بعدی بگویید."
        )

    if "style" in updates:
        reply_parts.append(
            "سبک مراسم فعلاً فقط در مکالمه ثبت می‌شود؛ "
            "هنوز فیلتر خدمات بر اساس سبک فعال نیست."
        )

    reply = "\n".join(reply_parts)

    history.extend([
        {"role": "user", "text": message},
        {"role": "assistant", "text": reply},
    ])

    return {
        "needs": needs,
        "pending_field": next_field,
        # تاریخچه نمایشی محدود است؛ نیازهای ثبت‌شده حذف نمی‌شوند.
        "history": history[-12:],
    }