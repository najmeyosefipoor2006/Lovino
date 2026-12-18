"""تشخیص قطعی نیت محاسبه بودجه با رجکس محافظه‌کارانه (بدون LLM، بدون وابستگی خارجی)."""

import re
from typing import Optional, Tuple

from .budget import MAX_BUDGET, MAX_GUESTS, compute_budget

# ارقام فارسی/عربی/لاتین
_DIGIT_MAP = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")

_INT_RE = r"[0-9][0-9,\u066C]*"
# عدد + واحد اختیاری: میلیارد / میلیون / هزار (تومان اختیاری)
_NUM_UNIT_RE = re.compile(
    rf"({_INT_RE})\s*(میلیارد|میلیون|هزار|billion|million|thousand)?\s*(تومان|toman)?",
    re.IGNORECASE,
)
# کلیدواژه‌های بودجه و مهمان
_BUDGET_HINTS = ("بودجه", "هزینه", "مبلغ کل", "کل هزینه", "budget", "cost", "total")
_GUEST_HINTS = ("مهمان", "نفر", "مدعو", "guests", "guest")


def _to_int(raw: str) -> Optional[int]:
    digits = raw.translate(_DIGIT_MAP).replace(",", "").replace("\u066C", "").strip()
    if not digits.isdigit():
        return None
    return int(digits)


def _scale(number: int, unit: Optional[str]) -> Optional[int]:
    u = unit.lower() if unit else ""
    if u in ("میلیارد", "billion"):
        return number * 1_000_000_000
    if u in ("میلیون", "million"):
        return number * 1_000_000
    if u in ("هزار", "thousand"):
        return number * 1_000
    return number


def _find_number(text: str, hints: Tuple[str, ...]) -> Optional[int]:
    """اولین عدد نزدیک یکی از کلیدواژه‌ها را پیدا می‌کند (پنجره 40 نویسه)."""
    for hint in hints:
        for m in re.finditer(re.escape(hint), text):
            window = text[m.start(): m.start() + 40]
            nm = _NUM_UNIT_RE.search(window)
            if nm:
                value = _to_int(nm.group(1))
                if value is not None:
                    value = _scale(value, nm.group(2))
                    if value is not None:
                        return value
    return None


def parse_budget_intent(text: str) -> Optional[dict]:
    """اگر با کلیدواژه صریح بودجه و/یا مهمان پیدا شد، آن‌ها را برمی‌گرداند؛
    در غیر این صورت None (یعنی از مدل بپرس). محافظه‌کارانه: نیت فقط با کلیدواژه صریح قبول است."""
    if not text or not isinstance(text, str):
        return None
    has_budget_hint = any(h in text for h in _BUDGET_HINTS)
    has_guest_hint = any(h in text for h in _GUEST_HINTS)
    if not (has_budget_hint or has_guest_hint):
        return None

    budget = _find_number(text, _BUDGET_HINTS) if has_budget_hint else None
    guests = _find_number(text, _GUEST_HINTS) if has_guest_hint else None
    # اعتبارسنجی محدوده؛ اگر خارج محدوده بود همان فیلد کنار گذاشته می‌شود
    if budget is not None and not (1 <= budget <= MAX_BUDGET):
        budget = None
    if guests is not None and not (1 <= guests <= MAX_GUESTS):
        guests = None
    if budget is None and guests is None:
        return None
    return {"budget": budget, "guests": guests}


def run_budget_tool(text: str, saved_guests: Optional[int]) -> Optional[str]:
    """اگر نیت صریح بود، محاسبه محلی قطعی اجرا و نتیجه فشرده برمی‌گردد؛ وگرنه None.
    saved_guests فقط اگر قبلاً ذخیره و معتبر باشد استفاده می‌شود."""
    intent = parse_budget_intent(text)
    if intent is None:
        return None
    budget = intent.get("budget")
    guests = intent.get("guests")
    if budget is not None and guests is None:
        guests = saved_guests  # فقط مقدار ذخیره‌شده‌ی معتبر
    if budget is None or guests is None:
        return None
    try:
        result = compute_budget(budget, guests)
    except ValueError:
        return None
    return result.to_context()
