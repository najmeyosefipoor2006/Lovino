import re
from decimal import Decimal


DIGIT_TRANSLATION = str.maketrans(
    "۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩يك",
    "01234567890123456789یک",
)


def normalize_text(value):
    text = str(value).translate(DIGIT_TRANSLATION)
    text = text.replace("\u200c", " ")
    text = text.replace("٫", ".")
    text = re.sub(r"(?<=\d)[,٬](?=\d)", "", text)
    return re.sub(r"\s+", " ", text).strip()


def extract_wedding_needs(message, cities):
    """
    خروجی:
        initial: مقادیر اولیه فرم برنامه‌ریز
        notes: مواردی که کاربر باید بررسی کند

    cities باید شامل نام شهرهای واقعی کاتالوگ باشد.

    قاعده‌ی مهم: اگر کاربر درباره‌ی یک فیلد صریحاً حرفی نزده باشد،
    آن کلید در خروجی ظاهر نمی‌شود (حتی با مقدار False). این کار
    اجازه می‌دهد ترجیحات قبلی کاربر در مکالمه‌ی چندنوبتی حفظ شوند.
    """
    text = normalize_text(message)
    initial = {}
    notes = []

    # ۱. شهر: فقط از میان شهرهای واقعی کاتالوگ
    matched_cities = {}

    for city in cities:
        normalized_city = normalize_text(city)

        if not normalized_city:
            continue

        pattern = rf"(?<!\w){re.escape(normalized_city)}(?!\w)"

        if re.search(pattern, text):
            matched_cities[normalized_city] = city

    if len(matched_cities) == 1:
        initial["city"] = next(iter(matched_cities.values()))
    elif len(matched_cities) > 1:
        notes.append("چند شهر پیدا شد؛ شهر موردنظر را خودتان انتخاب کنید.")
    else:
        notes.append("شهر شناسایی نشد؛ آن را در فرم وارد کنید.")

    # ۲. تعداد مهمان: مانند «۲۰۰ مهمان» یا «۲۰۰ نفر»
    guest_matches = re.findall(
        r"(?<![\w.])(\d+)\s*(?:مهمان|مهمون|نفر)(?!\w)",
        text,
    )

    guest_counts = {int(value) for value in guest_matches}

    if len(guest_counts) == 1 and next(iter(guest_counts)) > 0:
        initial["guest_count"] = next(iter(guest_counts))
    elif len(guest_counts) > 1:
        notes.append("چند تعداد مهمان پیدا شد؛ تعداد نهایی را مشخص کنید.")
    else:
        notes.append("تعداد مهمان را به شکل «۲۰۰ مهمان» وارد کنید.")

    # ۳. بودجه: فقط با عنوان صریح «بودجه کل» یا «کل بودجه»
    budget_pattern = (
        r"(?<!\w)(?:بودجه کل|کل بودجه)(?!\w)"
        r"\s*(?:من|ما)?\s*[:：]?\s*"
        r"(\d+(?:\.\d+)?)\s*"
        r"(هزار|میلیون|میلیارد)?\s*"
        r"(تومان|تومن|ریال)(?!\w)"
    )

    budget_matches = re.findall(budget_pattern, text)

    if len(budget_matches) == 1:
        number, scale, currency = budget_matches[0]

        multipliers = {
            "": Decimal("1"),
            "هزار": Decimal("1000"),
            "میلیون": Decimal("1000000"),
            "میلیارد": Decimal("1000000000"),
        }

        amount = Decimal(number) * multipliers[scale]

        if currency == "ریال":
            amount /= Decimal("10")

        if amount > 0 and amount == amount.to_integral_value():
            initial["total_budget"] = int(amount)
        else:
            notes.append("بودجه باید مبلغ مثبت و صحیحی به تومان باشد.")

    elif len(budget_matches) > 1:
        notes.append("چند بودجه کل پیدا شد؛ مبلغ نهایی را مشخص کنید.")
    else:
        notes.append(
            "بودجه شناسایی نشد؛ مثلاً بنویسید: "
            "«بودجه کل ۱۵۰ میلیون تومان»."
        )

    # ۴. امکانات: فقط درخواست صریح تشخیص داده می‌شود.
    #
    # قاعده:
    #   - «پارکینگ می‌خوام»          → True
    #   - «بدون پارکینگ» / «نمی‌خوام» → False
    #   - «چیزی نگفت»                → کلید اضافه نمی‌شود (نه True، نه False)
    features = {
        "require_parking": "پارکینگ",
        "require_open_space": "فضای باز",
    }

    for field_name, label in features.items():
        escaped_label = re.escape(label)

        negative_pattern = (
            rf"(?:بدون\s+{escaped_label}(?!\w)|"
            rf"(?<!\w){escaped_label}\s+"
            rf"(?:نمی\s*خواهم|نمی\s*خوام|نمی\s*خواهیم|نمی‌خواهم|نمی‌خوام|"
            rf"لازم نیست|نیاز نیست|مهم نیست)(?!\w))"
        )

        positive_pattern = (
            rf"(?<!\w){escaped_label}\s+"
            rf"(?:می\s*خواهم|می\s*خوام|می\s*خواهیم|می‌خواهم|می‌خوام|"
            rf"لازم دارم|لازم داریم|لازم است|ضروری است)(?!\w)"
        )

        if re.search(negative_pattern, text):
            initial[field_name] = False
            notes.append(
                f"«{label}» الزامی در نظر گرفته نشد؛ "
                "این به معنی حذف خدمات دارای این امکان نیست."
            )
        elif re.search(positive_pattern, text):
            initial[field_name] = True
        else:
            # ← تغییر کلیدی: مقدار پیش‌فرض نمی‌گذاریم.
            # اگر اسم فیلد در متن بود ولی درخواست واضح نبود،
            # فقط هشدار می‌دهیم (ولی مقدار را ست نمی‌کنیم).
            if label in text:
                notes.append(
                    f"درخواست «{label}» واضح نبود؛ "
                    "گزینه مربوط را در فرم بررسی کنید."
                )

    notes.append(
        "اطلاعات استخراج‌شده پیشنهادی هستند؛ "
        "پیش از جستجو همه فیلدها را بررسی کنید."
    )

    return initial, notes