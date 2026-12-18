"""پیشنهاد تقسیم بودجه عروسی — تابع خالص و مستقل از جنگو."""

from decimal import Decimal, InvalidOperation

# وزن‌های تصویری و قابل ویرایش (جمع = ۱۰۰)
_ALLOCATION_WEIGHTS = (
    ("talar_va_ghazaye_majles", Decimal("50"), "تالار و پذیرایی"),
    ("arayesh", Decimal("8"), "آرایش و زیبایی"),
    ("akkasi", Decimal("10"), "عکاسی و فیلم‌برداری"),
    ("lebass", Decimal("10"), "لباس عروس و داماد"),
    ("gol_va_tazyinat", Decimal("7"), "گل و تزئینات"),
    ("kart_tahvil_various", Decimal("5"), "کارت، ایاب‌وذهاب و متفرقه"),
    ("ehtiat", Decimal("10"), "بودجه اضطراری"),
)

MAX_BUDGET = Decimal(10) ** 18
MAX_GUESTS = 100000


def _to_integer_decimal(value):
    """Decimal صحیح، متناهی و مثبت؛ در غیر این صورت None."""
    if value is None or isinstance(value, bool):
        return None
    try:
        number = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return None
    if not number.is_finite() or number <= 0:
        return None
    if number != number.to_integral_value():
        return None
    return number


def _to_guest_count(value):
    """int در بازه ۱ تا ۱۰۰۰۰۰؛ در غیر این صورت None (boolean رد می‌شود)."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, float):
        return None
    number = _to_integer_decimal(value)
    if number is None:
        return None
    guests = int(number)
    if guests < 1 or guests > MAX_GUESTS:
        return None
    return guests


def build_budget_advice(needs):
    """پیشنهاد تقسیم تصویری بودجه؛ ورودی نامعتبر/ناقص => None."""
    if not isinstance(needs, dict):
        return None

    total = _to_integer_decimal(needs.get("total_budget"))
    if total is None or total > MAX_BUDGET:
        return None

    guests = _to_guest_count(needs.get("guest_count"))
    if guests is None:
        return None

    total_int = int(total)

    # همه سهم‌ها کف می‌شوند و باقیمانده دقیق روی ردیف آخر می‌ماند.
    weights_total = sum(w for _, w, _ in _ALLOCATION_WEIGHTS)
    rows = []
    allocated = 0
    last = len(_ALLOCATION_WEIGHTS) - 1
    for index, (key, weight, label) in enumerate(_ALLOCATION_WEIGHTS):
        if index == last:
            amount = total_int - allocated
        else:
            amount = (total_int * weight) // weights_total
            allocated += amount
        rows.append({
            "key": key,
            "label": label,
            "percent": int(weight),
            "amount": amount,
            "amount_display": f"{amount:,}",
        })

    hall_per_guest = rows[0]["amount"] // guests

    assumptions = [
        "این تقسیم‌بندی کاملاً تصویری است؛ قیمت بازار یا ارزیابی کفایت "
        "بودجه شما نیست.",
        "وزن‌های پیشنهادی قابل ویرایش هستند و صرفاً نقطه شروع گفت‌وگو "
        "هستند.",
        "سهم تالار شامل پذیرایی فقط وقتی است که پکیج تالار پذیرایی را هم "
        "شامل شود؛ در غیر این صورت هزینه پذیرایی جداگانه در نظر بگیرید.",
        "مبلغ‌ها به تومان و تقریبی هستند؛ برای تصمیم نهایی از استعلام "
        "رسمی خدمات استفاده کنید.",
    ]

    return {
        "budget_display": f"{total_int:,}",
        "guest_count": guests,
        "hall_per_guest_display": f"{hall_per_guest:,}",
        "rows": rows,
        "assumptions": assumptions,
    }
