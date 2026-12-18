"""Catalog-grounded economy scenarios. No assumed market discounts."""
from ai_chat.planner import build_package


def compare_economy(facts, target_percent=0, fewer_guests=0, protected=(), excluded=()):
    baseline_facts = {**facts, "selection_mode": "balanced"}
    baseline_facts.pop("pinned_services", None)
    economic_facts = {**baseline_facts, "selection_mode": "economy", "budget": max(1, facts["budget"] * (100 - target_percent) // 100), "guest_count": facts["guest_count"] - fewer_guests,
                      "priorities": list(dict.fromkeys(protected)), "excluded_categories": list(dict.fromkeys(excluded))}
    baseline, economic = build_package(baseline_facts), build_package(economic_facts)
    before = {row["key"]: row for row in baseline["rows"]}
    comparisons = []
    for row in economic["rows"]:
        original = before[row["key"]]
        old, new = original["service"], row["service"]
        comparable = bool(old and new)
        comparisons.append({"key": row["key"], "label": row["label"], "before": old["cost"] if old else None,
                            "after": new["cost"] if new else None, "saving": old["cost"] - new["cost"] if comparable else None,
                            "protected": row["key"] in protected, "status": row["status"],
                            "note": "طبق انتخاب شما حذف شده؛ با خدمت ارزان‌تر یکی نیست" if row["status"] == "excluded" else "هر دو گزینه قیمت ثبت‌شده دارند" if comparable else "مقایسه عددی کامل نیست؛ یک طرف خدمت انتخاب‌شده ندارد"})
    comparable_saving = sum(row["saving"] for row in comparisons if row["saving"] is not None)
    comparable_count = sum(row["saving"] is not None for row in comparisons)
    selected_before = {row["key"] for row in baseline["rows"] if row["service"]}
    selected_after = {row["key"] for row in economic["rows"] if row["service"]}
    return {"baseline": baseline, "economic": economic, "comparisons": comparisons,
            "comparable_saving": comparable_saving, "comparable_count": comparable_count,
            "same_coverage": selected_before == selected_after,
            "budget_reduction": facts["budget"] - economic_facts["budget"], "fewer_guests": fewer_guests,
            "principles": ["اول نیازهای مهم‌تان را حفظ کنید؛ گرانی به‌تنهایی معیار کیفیت نیست.", "برای کاهش هزینه از امکانات اضافه، تعداد واقعی مهمان، منوی روشن، لباس اجاره‌ای و گل فصلی شروع کنید.", "پذیرایی کافی، بهداشت، دسترسی مهمان‌ها، تیم قابل اعتماد و قرارداد روشن را حفظ کنید.", "کاهش سقف بودجه یک هدف است؛ صرفه‌جویی محقق‌شده یا تخفیف بازار محسوب نمی‌شود.", "قیمت‌ها از دیتابیس‌اند؛ موجودی تاریخ و قیمت نهایی نیاز به استعلام دارند."]}
