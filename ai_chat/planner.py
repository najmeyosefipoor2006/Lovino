"""Select a wedding package exclusively from catalog rows; never synthesize vendors."""
from datetime import timedelta

from django.conf import settings
from django.utils import timezone

from catalog.models import Hall, Service
from catalog.pricing import estimate_service_cost
from .budget import FA_LABELS, compute_budget
from .extractors import normalize_text

CATEGORIES = {"hall": "hall", "salon": "beauty_salon", "photo": "photographer", "dress": "dress", "decor": "decoration", "music": "music", "transport": "transport", "cake": "cake", "invitations": "invitation"}


def serialize_service(service, guests):
    price_date = service.last_price_checked_at
    stale = not price_date or price_date < (timezone.localdate() if settings.USE_TZ else timezone.now().date()) - timedelta(days=180)
    cost = estimate_service_cost(service, guests)
    hall = service if isinstance(service, Hall) else None
    return {
        "id": service.pk, "name": service.name, "city": service.city,
        "address": service.address, "phone": service.phone,
        "description": service.description[:800], "style": service.style,
        "tier": service.tier, "is_demo": service.is_demo,
        "base_price": service.base_price, "price_per_guest": service.price_per_guest,
        "cost": cost, "pricing_mode": service.pricing_mode,
        "price_checked_at": price_date.isoformat() if price_date else None,
        "price_stale": stale,
        "min_capacity": hall.min_capacity if hall else None,
        "max_capacity": hall.max_capacity if hall else None,
        "has_parking": hall.has_parking if hall else None,
        "has_open_space": hall.has_open_space if hall else None,
        "price_note": "ورودی + هزینه پذیرایی مهمان‌ها" if service.service_type == "hall" and service.pricing_mode in {"auto", "base_plus_guest"} else "قیمت پایه ثبت‌شده؛ جزئیات پکیج نیاز به استعلام دارد",
    }


def _candidates(category, facts):
    model = Hall if category == "hall" else Service
    query = model.objects.filter(is_active=True, city__iexact=facts["city"], service_type=CATEGORIES[category])
    query = query.exclude(pk__in=facts.get("excluded_service_ids", []))
    if not settings.WEDDING_ALLOW_DEMO:
        query = query.filter(is_demo=False)
    if category == "hall":
        query = query.filter(max_capacity__gte=facts["guest_count"])
        query = query.exclude(min_capacity__gt=facts["guest_count"])
        if facts.get("require_parking"):
            query = query.filter(has_parking=True)
        if facts.get("require_open_space"):
            query = query.filter(has_open_space=True)
        if facts.get("forbid_parking"):
            query = query.filter(has_parking=False)
        if facts.get("forbid_open_space"):
            query = query.filter(has_open_space=False)
    return [serialize_service(service, facts["guest_count"]) for service in query.order_by("pk")]


def _rank(service, facts, category=""):
    style = normalize_text(facts.get("style", ""))
    style_match = bool(style and style != "بدون ترجیح" and style in normalize_text(service["style"]))
    tier = {"economy": 0, "standard": 1, "premium": 2}.get(service["tier"], 1)
    if facts.get("selection_mode") == "alternative":
        already = facts.get("variant_reference_ids", {}).get(category, [])
        return (service["is_demo"], service["id"] in already, -int(style_match), -tier, not bool(service["phone"] and service["address"]), service["price_stale"], service["cost"], service["id"])
    if facts.get("selection_mode") == "economy" and category not in facts.get("priorities", []):
        return (service["is_demo"], service["cost"], -int(style_match), service["id"])
    return (service["is_demo"], -int(style_match), -tier, not bool(service["phone"] and service["address"]), service["price_stale"], service["cost"], service["id"])


def build_package(facts):
    budget = compute_budget(facts["budget"], facts["guest_count"], facts.get("priorities", []), facts.get("excluded_categories", []), facts.get("category_limits", {}), facts.get("low_priorities", []))
    amounts = dict(budget.amounts)
    rows = []
    available = {}
    for category in CATEGORIES:
        row = {"key": category, "label": FA_LABELS[category], "allocation": amounts[category], "service": None, "alternative": None}
        if category in facts.get("excluded_categories", []):
            row.update(status="excluded", reason="طبق ترجیح شما از پکیج حذف شده")
            rows.append(row)
            continue
        candidates = _candidates(category, facts)
        pinned_id = facts.get("pinned_services", {}).get(category)
        if pinned_id is not None:
            candidates = [item for item in candidates if item["id"] == pinned_id]
        priced = [item for item in candidates if item["cost"] is not None]
        available[category] = priced
        within = sorted([item for item in priced if item["cost"] <= amounts[category]], key=lambda item: _rank(item, facts, category))
        if within:
            row.update(status="selected", service=within[0], reason="متناسب با سهم بودجه و شرایط مراسم")
        elif priced:
            cheapest = min(priced, key=lambda item: (item["cost"], item["is_demo"], item["id"]))
            row.update(status="over_budget", alternative=cheapest, reason="گزینه ثبت‌شده از سهم فعلی این بخش گران‌تر است")
        elif candidates:
            row.update(status="unpriced", alternative=candidates[0], reason="قیمت این خدمت ثبت نشده؛ نیاز به استعلام")
        else:
            row.update(status="missing", reason="خدمت نگه‌داشته‌شده دیگر فعال یا مطابق شرایط نیست؛ پکیج را دوباره با مشاور بررسی کن" if pinned_id else "خدمت مطابق شهر و شرایط شما در دیتابیس ثبت نشده")
        rows.append(row)

    # Reassign only unused funds from priced categories; protect missing services,
    # miscellaneous costs and emergency reserve from accidental overspending.
    eligible = [row for row in rows if row["status"] == "over_budget" and row["alternative"]["cost"] <= facts.get("category_limits", {}).get(row["key"], facts["budget"])]
    deficits = sum(max(0, row["alternative"]["cost"] - row["allocation"]) for row in eligible)
    donors = [row for row in rows if row["status"] == "selected"]
    donor_balance = sum(row["allocation"] - row["service"]["cost"] for row in donors)
    reallocated = False
    if deficits and deficits <= donor_balance:
        remaining = deficits
        for row in sorted(donors, key=lambda row: (row["key"] in facts.get("priorities", []), row["key"])):
            take = min(remaining, row["allocation"] - row["service"]["cost"])
            row["allocation"] -= take
            amounts[row["key"]] -= take
            remaining -= take
        for row in eligible:
            if row["status"] == "over_budget":
                increase = row["alternative"]["cost"] - row["allocation"]
                row["allocation"] += increase
                amounts[row["key"]] += increase
                row.update(status="selected", service=row.pop("alternative"), reason="با انتقال بودجه آزاد سایر بخش‌ها در پکیج جا گرفت")
                row["alternative"] = None
        reallocated = True

    selected = [row for row in rows if row["status"] == "selected"]
    requested_style = normalize_text(facts.get("style", ""))
    if requested_style and requested_style != "بدون ترجیح":
        for row in selected:
            if requested_style not in normalize_text(row["service"]["style"]):
                row["reason"] += "؛ سبک ثبت‌شده دقیقاً با ترجیح شما تطابق ندارد و نیاز به هماهنگی دارد"
    unresolved = [row for row in rows if row["status"] not in {"selected", "excluded"}]
    total = sum(row["service"]["cost"] for row in selected)
    pending = sum(row["allocation"] for row in unresolved)
    held = amounts["reserve"] + amounts["misc"] + pending
    minimum_known = sum(min(item["cost"] for item in available[row["key"]]) for row in rows if available.get(row["key"]))
    minimum_required = minimum_known + sum(row["allocation"] for row in rows if row["status"] in {"missing", "unpriced"}) + amounts["reserve"] + amounts["misc"]
    shortfall = max(0, minimum_required - facts["budget"])
    advice = []
    hall = next((row["service"] for row in selected if row["key"] == "hall"), None)
    if shortfall:
        advice.append(f"برای گزینه‌های قیمت‌دار موجود و سهم بخش‌های باقی‌مانده، حداقل {shortfall:,} تومان کسری داری. تعداد مهمان، منوی پذیرایی یا شرایط تالار رو سبک‌تر کن؛ این مقدار برآورد قیمت بازار نیست.")
    if hall and hall["price_per_guest"] and hall["pricing_mode"] != "fixed":
        advice.append(f"با همین نرخ تالار، ۱۰ مهمان کمتر حدود {hall['price_per_guest'] * 10:,} تومان از هزینه پذیرایی کم می‌کنه؛ حداقل ظرفیت و قرارداد رو بررسی کن.")
    advice.append("برای صرفه‌جویی، اول منوی پذیرایی، اجاره لباس، گل فصلی و دعوت‌نامه دیجیتال رو بررسی کن. کیفیت عکاسی و بندهای قرارداد رو فقط برای کاهش قیمت قربانی نکن.")
    if reallocated:
        advice.append("سهم بعضی دسته‌ها رو از بودجه آزاد دسته‌های دیگه تنظیم کردم؛ ذخیره اضطراری و سهم خدمات ناموجود حفظ شده.")
    if unresolved:
        advice.append("این پکیج هنوز کامل نیست: بخش‌های مشخص‌شده به ثبت خدمت یا استعلام نیاز دارن. سهمشون کنار گذاشته شده و در جمع خدمات انتخاب‌شده حساب نشده.")
    for row in unresolved:
        if row["status"] == "over_budget" and row["key"] in facts.get("category_limits", {}):
            advice.append(f"سقف تعیین‌شده برای {row['label']} رعایت شد؛ برای انتخاب خدمت، باید گزینه ارزان‌تر ثبت بشه یا خودت سقف این بخش رو تغییر بدی.")
    has_demo = any((row.get("service") or row.get("alternative") or {}).get("is_demo") for row in rows)
    notices = ["قیمت‌ها بر اساس اطلاعات ثبت‌شده و به تومان‌اند. موجودی تاریخ مراسم، جزئیات پذیرایی، مالیات و قرارداد باید با ارائه‌دهنده تأیید بشن."]
    if facts.get("package_brief", {}).get("features"):
        notices.append("جزئیات درخواستی شما: " + facts["package_brief"]["features"] + " — فقط پارکینگ و فضای باز تالار به‌صورت خودکار بررسی می‌شوند؛ سایر جزئیات نیاز به تأیید ارائه‌دهنده دارند.")
    if has_demo:
        notices.insert(0, "داده‌های نمایشی در این پکیج وجود داره؛ نام، شماره و قیمتشون تأییدشده نیست و برای رزرو واقعی مناسب نیستن.")
    if any((row.get("service") or row.get("alternative") or {}).get("price_stale") for row in rows):
        notices.append("بعضی قیمت‌ها قدیمی‌اند یا تاریخ بررسی ندارن؛ کنار هر خدمت مشخص شده.")
    return {
        "title": f"پکیج پیشنهادی عروسی در {facts['city']}", "facts": dict(facts),
        "budget": facts["budget"], "guest_count": facts["guest_count"], "city": facts["city"],
        "style": facts.get("style") or "بدون ترجیح", "rows": rows,
        "allocations": [{"key": key, "label": FA_LABELS[key], "amount": value, "percent": round(value * 100 / facts["budget"], 1)} for key, value in amounts.items()],
        "total_selected": total, "pending_allocation": pending, "reserve": amounts["reserve"],
        "misc": amounts["misc"], "free_balance": max(0, facts["budget"] - total - held),
        "minimum_required": minimum_required, "shortfall": shortfall,
        "complete": not unresolved, "selected_count": len(selected), "has_demo": has_demo,
        "reallocated": reallocated, "advice": advice, "notices": notices,
        "generated_at": timezone.now().isoformat(),
    }


def build_package_variants(facts):
    """Build distinct database-backed choices with the same user constraints.

    Every option uses the full budget, guest count, exclusions, hard venue
    requirements and category caps. The economic ranking prefers cheaper
    non-priority services. The alternate ranking prefers different eligible
    providers, never lifting a cap or inventing an unpriced service.
    """
    definitions = (
        ("balanced", "پیشنهاد متعادل", "انتخاب بر اساس سبک، اولویت‌ها و اطلاعات ثبت‌شده"),
        ("economy", "انتخاب اقتصادی", "ترجیح گزینه کم‌هزینه در بخش‌های غیر اولویت‌دار"),
        ("alternative", "ترکیب جایگزین", "ارائه‌دهندگان متفاوت، در صورت وجود گزینه واجد شرایط"),
    )
    if facts.get("selection_mode") == "economy":
        definitions = (definitions[1], definitions[0], definitions[2])
    packages, signatures = [], set()
    references = {}
    for key, title, description in definitions:
        candidate_facts = {**facts, "selection_mode": key}
        if key == "alternative":
            candidate_facts["variant_reference_ids"] = references
        package = build_package(candidate_facts)
        signature = tuple((row["key"], row["status"], (row["service"] or {}).get("id")) for row in package["rows"])
        if signature in signatures:
            continue
        signatures.add(signature)
        package["facts"].pop("variant_reference_ids", None)
        package["variant_key"] = key
        package["variant_label"] = title
        package["variant_description"] = description
        package["title"] = f"{title} برای عروسی در {package['city']}"
        packages.append(package)
        for row in package["rows"]:
            if row["service"]:
                references.setdefault(row["key"], []).append(row["service"]["id"])
    return packages


def format_package(package):
    lines = [package["title"], f"بودجه: {package['budget']:,} تومان | مهمان: {package['guest_count']} | سبک: {package['style']}"]
    for row in package["rows"]:
        service = row["service"]
        lines.append(f"\n{row['label']} — سهم: {row['allocation']:,} تومان")
        if service:
            lines += [f"{service['name']} | هزینه: {service['cost']:,} تومان", f"آدرس: {service['address'] or 'ثبت نشده'}", f"تماس: {service['phone'] or 'ثبت نشده'}"]
            if service["is_demo"]:
                lines.append("داده نمایشی — تأیید نشده")
        else:
            lines.append(row["reason"])
    lines += [f"\nجمع خدمات انتخاب‌شده: {package['total_selected']:,} تومان", f"سهم خدمات تکمیل‌نشده: {package['pending_allocation']:,} تومان", f"ذخیره اضطراری: {package['reserve']:,} تومان", f"متفرقه: {package['misc']:,} تومان", f"بودجه آزاد: {package['free_balance']:,} تومان"]
    lines.extend(package["advice"] + package["notices"])
    return "\n".join(lines)
