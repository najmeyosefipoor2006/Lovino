"""Integer-only wedding budgeting. The final reserve absorbs rounding."""
from dataclasses import dataclass

MAX_BUDGET = 10**15
MAX_GUESTS = 100000
PERCENTS = {"hall": 50, "salon": 8, "photo": 10, "dress": 8, "decor": 7, "music": 4, "transport": 3, "cake": 2, "invitations": 1, "misc": 2, "reserve": 5}
FA_LABELS = {"hall": "تالار و پذیرایی", "salon": "آرایش و زیبایی", "photo": "عکاسی و فیلم‌برداری", "dress": "مزون و لباس", "decor": "گل‌آرایی و دکور", "music": "موسیقی", "transport": "ماشین و حمل‌ونقل", "cake": "کیک و شیرینی", "invitations": "کارت دعوت", "misc": "هزینه‌های متفرقه", "reserve": "ذخیره اضطراری"}


@dataclass
class BudgetResult:
    total_budget: int
    guest_count: int
    hall_per_guest: int
    amounts: dict

    def to_context(self):
        lines = [f"بودجه کل: {self.total_budget:,} تومان", f"تعداد مهمان: {self.guest_count:,} نفر"]
        lines += [f"{FA_LABELS[key]}: {value:,} تومان" for key, value in self.amounts.items()]
        return "\n".join(lines)


def compute_budget(total_budget, guest_count, priorities=(), excluded=(), limits=None, low_priorities=()):
    if type(total_budget) is not int or not 1 <= total_budget <= MAX_BUDGET:
        raise ValueError("بودجه باید عدد صحیح مثبت و حداکثر یک میلیون میلیارد تومان باشد.")
    if type(guest_count) is not int or not 1 <= guest_count <= MAX_GUESTS:
        raise ValueError("تعداد مهمان باید عدد صحیح بین ۱ و ۱۰۰٬۰۰۰ باشد.")
    weights = {key: value for key, value in PERCENTS.items() if key not in {"reserve", "misc"}}
    for key in excluded:
        if key in weights:
            weights[key] = 0
    for key in priorities:
        if key in weights and weights[key]:
            weights[key] *= 2
    for key in low_priorities:
        if key in weights and key not in priorities:
            weights[key] = max(1, weights[key] // 2) if weights[key] else 0
    spendable = total_budget * 93 // 100
    denominator = sum(weights.values())
    amounts = {key: spendable * weight // denominator if denominator else 0 for key, weight in weights.items()}
    limits = limits or {}
    released = 0
    for key, limit in limits.items():
        if key in amounts and type(limit) is int and limit >= 0:
            released += max(0, amounts[key] - limit)
            amounts[key] = min(amounts[key], limit)
    recipients = {key: weight for key, weight in weights.items() if key not in limits and weight}
    if recipients and released:
        recipient_total = sum(recipients.values())
        for key, weight in recipients.items():
            amounts[key] += released * weight // recipient_total
    amounts["misc"] = total_budget * 2 // 100
    amounts["reserve"] = total_budget - sum(amounts.values())
    return BudgetResult(total_budget, guest_count, amounts["hall"] // guest_count, amounts)
