"""Dialogue orchestration: deterministic procurement, contextual language-model advice."""
import json
import logging
import re
from dataclasses import dataclass

from catalog.models import Service
from django.utils import timezone
from django.conf import settings
from .budget import FA_LABELS
from .brief import STAGES as BRIEF_STAGES, QUESTIONS as BRIEF_QUESTIONS, apply_answer, next_stage, categories as mentioned_categories
from .extractors import CATEGORY_WORDS, extract_updates, extract_budget, extract_guest_count, extract_city, normalize_numbers, normalize_text, parse_amount
from .knowledge import local_advice, find_guidance
from .ollama_client import OllamaUnavailableError, OllamaModelError
from .model_client import ask_model as ask_ollama
from .planner import build_package, build_package_variants
from .prompts import RESPONSE_SCHEMA, SYSTEM_PROMPT

logger = logging.getLogger(__name__)
QUESTIONS = {"budget": "بودجه کل مراسمت چقدره؟ مثلاً بگو «۵۰۰ میلیون تومان».", "guest_count": "حدوداً چند مهمان داری؟", "city": "مراسمت توی کدوم شهر برگزار می‌شه؟"}


@dataclass
class Reply:
    content: str
    facts: dict
    pending_field: str = ""
    payload: dict = None


def _facts_summary(facts):
    lines = []
    for field, label in {"budget": "بودجه", "guest_count": "مهمان", "city": "شهر", "style": "سبک", "wedding_date": "تاریخ"}.items():
        if facts.get(field) is not None:
            value = f"{facts[field]:,} تومان" if field == "budget" else facts[field]
            lines.append(f"{label}: {value}")
    if facts.get("priorities"):
        lines.append("اولویت‌ها: " + "، ".join(FA_LABELS[key] for key in facts["priorities"]))
    if facts.get("low_priorities"):
        lines.append("اهمیت کمتر: " + "، ".join(FA_LABELS[key] for key in facts["low_priorities"]))
    if facts.get("excluded_categories"):
        lines.append("بخش‌های حذف‌شده: " + "، ".join(FA_LABELS[key] for key in facts["excluded_categories"]))
    if facts.get("category_limits"):
        lines.extend(f"سقف {FA_LABELS[key]}: {amount:,} تومان" for key, amount in facts["category_limits"].items())
    lines.extend(facts.get("notes", []))
    return "\n".join(lines) or "هنوز اطلاعاتی درباره مراسمت نگفتی."


def _greeting(text):
    text = re.sub(r"(.)\1{2,}", r"\1", text).strip(" .!؟?")
    return text in {"سلام", "سلام خوبی", "سلام چطوری", "درود", "خوبی", "hi", "hello", "وقت بخیر", "صبح بخیر", "شب بخیر"}


def _is_advice(text):
    return bool(re.search(r"چطور|چجور|چه جوری|چیه|چیست|چرا|چه سوال|چه نکته|چی بپرسم|ویژگی|معیار|راهنما|چک لیست|هزینه های پنهان|فرق|رسوم|استرس|اضطراب|قرارداد|نظرت|اگه|اگر|مقایسه|مشکل.*خانواده|اقتصادی یعنی", text))


def _wants_package(text):
    return bool(re.search(r"پکیج|بچین|پکیچ|رزرو|ارزون تر|ارزان تر|گزینه بهتر|بهترشو|گرون تر|عوض کن|جایگزین کن", text) or (re.search(r"معرفی|پیدا کن|انتخاب کن|پیشنهاد بده|پیشنهاد کن|سراغ داری|می\s*خوام|میخوام|بهترین.*(?:کیه|کدومه|کجاست)|قیمت|شماره|آدرس", text) and any(normalize_text(word) in text for words in CATEGORY_WORDS.values() for word in words)))


def _validated_model_facts(items, message, pending, facts):
    updates = {}
    text = normalize_numbers(message)
    if re.search(r"(?<!\w)(?:اگه|اگر|فرض)(?!\w)", text):
        return updates
    for item in items[:12] if isinstance(items, list) else []:
        if not isinstance(item, dict):
            continue
        key, value, evidence = item.get("key"), item.get("value"), item.get("evidence")
        if not all(isinstance(value, str) for value in (key, value, evidence)) or not evidence.strip():
            continue
        if normalize_numbers(evidence) not in text:
            continue
        if key == "budget" and (re.search(r"بودجه|پولم|پول من|هزینه کل", evidence) or pending == "budget"):
            parsed, _ = extract_updates(evidence, facts, "budget")
            amount = parsed.get("budget") or parse_amount(evidence)
            if value.isdigit() and amount == int(value):
                updates[key] = amount
        elif key == "guest_count":
            parsed, _ = extract_updates(evidence, facts, "guest_count" if pending == "guest_count" else "")
            if value.isdigit() and parsed.get(key) == int(value):
                updates[key] = int(value)
        elif key in {"city", "style", "wedding_date"}:
            parsed, errors = extract_updates(evidence, facts)
            if not errors and parsed.get(key) and normalize_text(parsed[key]) == normalize_text(value):
                updates[key] = parsed[key]
        elif key == "notes" and value in message and len(value) <= 500 and re.search(r"دوست|ترجیح|اسم|نام|حساسیت|می\s*خوام|نمی\s*خوام", evidence):
            updates["notes"] = list(dict.fromkeys(facts.get("notes", []) + [value]))[-20:]
    return updates


def _safe_model_reply(reply, package):
    if not isinstance(reply, str) or not reply.strip():
        raise ValueError("Empty model reply")
    if re.search(r"[آ-ی][A-Za-z]|[A-Za-z][آ-ی]|پزشک\s+تالار", reply):
        raise ValueError("Malformed or nonsensical model response")
    # Contact details are rendered from database rows, never from model prose.
    if re.search(r"https?://|www\.|(?<!\d)0[1-9]\d{8,10}(?!\d)", normalize_text(reply)):
        raise ValueError("Ungrounded contact information")
    if re.search(r"\d[\d,٬]*\s*(?:میلیون|میلیارد|هزار)?\s*(?:تومان|تومن|ریال)", normalize_text(reply)):
        # Numeric procurement facts are returned as package cards, not model prose.
        raise ValueError("Model generated a price")
    if len(reply) > 1800 or re.search(r"(?:رزرو|پرداخت|حذف اطلاعات|حذف حساب|ثبت قرارداد).{0,25}(?:انجام شد|کردم|تایید شد|تأیید شد)|(?:شماره تماس|قیمت قطعی)\s*[:：]", normalize_text(reply)):
        raise ValueError("Unsupported action or oversized reply")
    sentences = [part.strip() for part in re.split(r"[.!؟?\n]+", reply) if len(part.strip()) > 15]
    if len(sentences) >= 3 and len(set(sentences)) < len(sentences) * 0.7:
        raise ValueError("Repetitive model response")
    if re.search(r"(?:یک|دو|سه|چهار|پنج|صد|دویست|پانصد)\s+(?:میلیون|میلیارد)\s*(?:تومان|تومن|ریال)", normalize_text(reply)):
        raise ValueError("Ungrounded written price")
    return reply.strip()


def _catalog_lookup(facts, pending_field, category):
    from urllib.parse import urlencode
    from django.urls import reverse
    from .planner import CATEGORIES
    query = {"type": CATEGORIES[category]}
    if facts.get("city"):
        query["city"] = facts["city"]
    return Reply("خدمات ثبت‌شده این دسته رو با قیمت و اطلاعات تماس در فهرست ببین؛ اطلاعات نمایشی و قیمت‌های نیازمند استعلام مشخص‌اند.", facts, pending_field, {"mode": "catalog_lookup", "catalog_link": reverse("catalog:service_list") + "?" + urlencode(query)})


def process_message(message, facts, pending_field="", history=(), latest_package=None, planning=None, latest_options=None):
    facts = dict(facts)
    previous_facts = dict(facts)
    text = normalize_text(message)
    if re.search(r"(?:حذف|پاک).*(?:اطلاعات|حساب|داده|تاریخچه)|(?:اطلاعات|حساب|داده|تاریخچه).*(?:حذف|پاک)", text):
        from django.urls import reverse
        return Reply("برای حذف اطلاعات یا حساب، بخش «حساب و حریم خصوصی» رو باز کن. می‌تونی حافظه، گفتگوها، پکیج‌ها یا اطلاعات برنامه رو جدا پاک کنی؛ حذف حساب هم با تأیید خودت انجام می‌شه. از داخل این پیام چیزی حذف نشده.", facts, pending_field, {"mode": "privacy", "privacy_link": reverse("accounts:privacy")})
    if text.strip(" .!؟?،") in {"مرسی", "ممنون", "ممنونم", "دمت گرم", "سپاس", "خیلی ممنون", "عالی بود"}:
        return Reply("خواهش می‌کنم! هر جا در برنامه مراسم نیاز به همراهی داشتی، بگو.", facts, pending_field, {})
    if planning:
        from weddings.context import answer_planning_question
        answer = answer_planning_question(text, planning)
        if answer:
            from django.urls import reverse
            return Reply(answer, facts, pending_field, {"mode": "planner", "planner_link": reverse("weddings:dashboard")})
    cities = Service.objects.filter(is_active=True).values_list("city", flat=True).distinct()
    updates, errors = extract_updates(message, facts, pending_field, cities)
    if errors:
        return Reply("\n".join(errors), facts, pending_field, {})
    relative_budget = re.search(r"بودجه.{0,20}?(\d+(?:\.\d+)?\s*(?:میلیارد|میلیون|هزار)\s*(?:تومان|تومن)?).{0,12}?(بیشتر|کمتر|اضافه)", normalize_numbers(message))
    if relative_budget and not re.search(r"اگه|اگر|فرض|[؟?]", text):
        delta = parse_amount(relative_budget.group(1))
        if not facts.get("budget") or not delta:
            return Reply("برای تغییر نسبی، اول بودجه فعلی رو بگو تا اشتباه حساب نکنم.", facts, pending_field, {})
        value = facts["budget"] + (-delta if relative_budget.group(2) == "کمتر" else delta)
        from .budget import MAX_BUDGET
        if not 1 <= value <= MAX_BUDGET:
            return Reply("با این تغییر بودجه معتبر نمی‌مونه؛ مبلغ قبلی حفظ شد.", facts, pending_field, {})
        updates["budget"] = value
    decrease = re.search(r"(\d+)\s*(?:نفر|مهمان|مهمون)\s*کمتر", normalize_numbers(message))
    if decrease and facts.get("guest_count") and not re.search(r"اگه|اگر|فرض|[؟?]", text):
        reduced = facts["guest_count"] - int(decrease.group(1))
        if reduced < 1:
            return Reply("با این کاهش، مهمانی باقی نمی‌مونه. اطلاعات قبلیت رو نگه داشتم؛ تعداد کمتری برای کاهش انتخاب کن.", facts, pending_field, {})
        updates["guest_count"] = reduced
    explicit_owned_facts = bool(re.search(r"بودجه|مهمان|مهمون|مراسمم|مراسم من|عروسیم|عروسی من|شهرم", text))
    advice = _is_advice(text)
    if pending_field in BRIEF_STAGES and re.search(r"[؟?]", text):
        # Questions during the interview are interruptions, not choices.
        advice = True
    if advice and not explicit_owned_facts:
        updates = {}
    if not advice and re.search(r"ارزون تر|ارزان تر|اقتصادی تر|کم هزینه تر|صرفه جویی کن|(?:پکیج|عروسی).*اقتصادی", text):
        updates["selection_mode"] = "economy"
    elif not advice and re.search(r"کیفیت بالاتر|گزینه بهتر|پکیج بهتر|بهترشو|ویژه تر", text):
        updates["selection_mode"] = "balanced"
    facts.update(updates)
    if _greeting(text):
        return Reply("سلام! من همراهتم تا عروسیت رو با خیال راحت برنامه‌ریزی کنی. می‌تونی درباره هر بخش مراسم سؤال بپرسی یا بودجه، تعداد مهمان و شهرت رو بگی تا یک پکیج برات بچینم.", facts, pending_field, {})
    if re.search(r"(?:چی|چه چیز|چه اطلاعاتی|چیایی).*یادت|یادته|اطلاعات من|حافظه|بودجه من چقدر|چند مهمان دارم|چند مهمون دارم", text):
        return Reply("این‌ها رو از مراسمت یادم هست:\n" + _facts_summary(facts), facts, pending_field, {})

    if latest_options and pending_field not in BRIEF_STAGES:
        if re.search(r"مقایسه|فرق.*پکیج|اختلاف.*پکیج|کدوم.*(?:ارزون|ارزان|کم هزینه)", text):
            lines = []
            for option in latest_options:
                status = "کامل" if option["complete"] else "ناقص؛ نیازمند استعلام یا تکمیل"
                lines.append(f"{option['variant_label']}: جمع خدمات انتخاب‌شده {option['total_selected']:,} تومان، {option['selected_count']} خدمت، {status}.")
            coverage = {tuple((row['key'], row['status']) for row in option['rows']) for option in latest_options}
            if len(coverage) > 1:
                lines.append("پوشش گزینه‌ها یکسان نیست؛ جمع کمتر لزوماً به معنی صرفه‌جویی نیست.")
            else:
                lines.append("این جمع‌ها فقط هزینه خدمات انتخاب‌شده هستند؛ ذخیره و بخش‌های تکمیل‌نشده جدا حساب می‌شن.")
            return Reply("\n".join(lines), facts, pending_field, {"mode": "comparison"})
        chosen = None
        if not (set(updates) - {"selection_mode"}) and re.search(r"انتخاب|می\s*پسند|میپسند|همین.*(?:خوبه|باشه)|می\s*خوام", text) and not re.search(r"اگر|اگه|فرض", text):
            if re.search(r"اقتصادی|ارزون|ارزان", text):
                chosen = next((option for option in latest_options if option["variant_key"] == "economy"), None)
            elif re.search(r"متعادل|اولی|اول|نخست", text):
                chosen = next((option for option in latest_options if option["variant_key"] == "balanced"), None)
            elif re.search(r"جایگزین|سومی|سوم", text):
                chosen = next((option for option in latest_options if option["variant_key"] == "alternative"), None)
            elif re.search(r"دومی|دوم", text) and len(latest_options) > 1:
                chosen = latest_options[1]
            if chosen:
                if chosen["variant_key"] in {"economy", "balanced"}:
                    facts["selection_mode"] = chosen["variant_key"]
                return Reply(f"«{chosen['variant_label']}» رو برای ادامه گفتگو در نظر گرفتم. می‌تونی جزئیاتش رو ببینی یا در برنامه مراسم ذخیره‌اش کنی.", facts, "", {"package": chosen, "mode": "catalog"})

    named = mentioned_categories(text)
    if pending_field in BRIEF_STAGES and re.search(r"[؟?]", text) and named and _wants_package(text) and not _is_advice(text):
        return _catalog_lookup(facts, pending_field, named[0])

    if pending_field in BRIEF_STAGES and not advice:
        if text.strip(" .!؟?،") in {"ادامه", "ادامه بده", "بریم ادامه"}:
            return Reply(BRIEF_QUESTIONS[pending_field], facts, pending_field, {"mode": "brief"})
        profile_changes = {key for key in updates if key in {"budget", "guest_count", "city", "wedding_date", "style"}}
        feature_words = re.search(r"پارکینگ|فضای باز|محوطه|شرط|امکانات", text)
        if profile_changes and not named and (pending_field != "brief_features" or not feature_words):
            return Reply("اطلاعات جدیدت ثبت شد. " + BRIEF_QUESTIONS[pending_field], facts, pending_field, {"mode": "brief"})
        # The brief parser owns category decisions; the generic extractor must not
        # infer exclusions or priorities from adjacent words in a list.
        for key in ("excluded_categories", "priorities", "low_priorities"):
            if key in previous_facts:
                facts[key] = previous_facts[key]
            else:
                facts.pop(key, None)
        facts, error = apply_answer(message, facts, pending_field)
        if error:
            return Reply(error + "\n" + BRIEF_QUESTIONS[pending_field], facts, pending_field, {"mode": "brief"})
        return _package_reply(facts)

    if re.search(r"اگه|اگر|کافیه|کافی است|می رسه|برسه", text) and (extract_budget(message) is not None or re.search(r"بودجه|هزینه|مهمان|مهمون|نفر", text)):
        scenario = dict(facts)
        for field, value in {"budget": extract_budget(message), "guest_count": extract_guest_count(message), "city": extract_city(message, cities)}.items():
            if value is not None:
                scenario[field] = value
        reduction = re.search(r"(\d+)\s*(?:نفر|مهمان|مهمون)\s*کمتر", normalize_numbers(message))
        if reduction and facts.get("guest_count"):
            count = facts["guest_count"] - int(reduction.group(1))
            if count < 1:
                return Reply("با این کاهش، مهمانی باقی نمی‌مونه. تعداد کمتر رو طوری انتخاب کن که دست‌کم یک نفر باقی بمونه؛ تعداد اصلی مراسمت تغییر نکرده.", facts, pending_field, {})
            scenario["guest_count"] = count
        if all(scenario.get(field) for field in QUESTIONS):
            if next_stage(facts):
                return _package_reply(facts, prefix="برای مقایسه دقیق، اول نیازهای پکیجت رو مشخص کنیم؛ بعد از تکمیل، سؤال فرضی رو دوباره بپرس. ")
            packages = build_package_variants(scenario)
            for package in packages:
                package["scenario"] = True
            return Reply("این برآورد برای مقایسه سناریویی است که پرسیدی؛ وضعیت دسته‌ها و کسری احتمالی رو بر اساس دیتابیس نشون می‌ده. اطلاعات مراسم اصلیت با سؤال فرضی تغییر نمی‌کنه.", facts, pending_field, {"package": packages[0], "packages": packages, "mode": "catalog"})

    if latest_package and not advice and re.search(r"عوض کن|جایگزین کن|گزینه دیگه", text):
        excluded_ids = list(facts.get("excluded_service_ids", []))
        for row in latest_package["rows"]:
            if row["service"] and any(normalize_text(word) in text for word in CATEGORY_WORDS.get(row["key"], [])):
                excluded_ids.append(row["service"]["id"])
        facts["excluded_service_ids"] = list(dict.fromkeys(excluded_ids))[-100:]

    # Answer contacts/selected-price questions exclusively from the package snapshot.
    if latest_package and not updates and re.search(r"شماره|تماس|آدرس|قیمت|اسم|چرا انتخاب", text):
        matches = [row for row in latest_package["rows"] if any(normalize_text(word) in text for word in CATEGORY_WORDS.get(row["key"], []))]
        if not matches and re.search(r"شماره|تماس|آدرس", text):
            matches = [row for row in latest_package["rows"] if row["service"]]
        if matches and (not advice or re.search(r"چرا.*انتخاب|دلیل انتخاب", text)):
            lines = []
            for row in matches:
                service = row["service"]
                if not service:
                    lines.append(f"{row['label']}: {row['reason']}")
                    continue
                lines.append(f"{row['label']}: {service['name']}\nهزینه ثبت‌شده: {service['cost']:,} تومان\nآدرس: {service['address'] or 'ثبت نشده'}\nتماس: {service['phone'] or 'ثبت نشده'}\nدلیل انتخاب: {row['reason']}")
                if service["is_demo"]:
                    lines.append("این اطلاعات نمایشی و تأییدنشده است.")
            return Reply("\n\n".join(lines), facts, pending_field, {})

    # A request for one supplier is a catalog lookup, not consent to build a
    # complete wedding package or invent a recommendation.
    if named and _wants_package(text) and not advice and not re.search(r"پکیج|پکیچ|مراسم.*بچین|عروسی.*بچین|عوض کن|جایگزین", text):
        return _catalog_lookup(facts, pending_field, named[0])

    wants_package = _wants_package(text) or bool(updates and any(key in updates for key in ("budget", "guest_count", "city", "style", "selection_mode", "priorities", "low_priorities", "category_limits", "excluded_categories", "require_parking", "require_open_space")))
    if wants_package and not advice:
        if latest_package and re.search(r"پکیج|پکیچ", text) and not updates and not re.search(r"ارزون|ارزان|اقتصادی|گران|گرون|بهتر|عوض|جایگزین|تغییر|اصلاح", text):
            facts["package_brief"] = {}
        return _package_reply(facts)
    economic_question = bool(re.search(r"اقتصادی|صرفه جویی|هزینه.*(?:کم|کاهش)|کمتر.*(?:خرج|هزینه)|بهتر.*(?:خرج|هزینه)", text))
    if economic_question and not updates:
        return _economy_reply(facts, pending_field)
    if updates and not advice:
        return Reply("اطلاعاتت رو یادم می‌مونه.\n" + _facts_summary(facts), facts, pending_field, {})

    if settings.WEDDING_AI_ENABLED and settings.WEDDING_AI_GUIDED_ANSWERS:
        from .guided_answers import direct_guidance
        guide = direct_guidance(text, facts)
        if guide:
            return Reply(guide, facts, pending_field, {"mode": "guide", "notice": "این پاسخ از راهنمای بررسی‌شده همراه ارائه شده است."})

    package_context = None
    if latest_package:
        package_context = {"budget": latest_package["budget"], "total_selected": latest_package["total_selected"], "complete": latest_package["complete"], "rows": [{"category": row["label"], "allocation": row["allocation"], "status": row["status"], "name": row["service"]["name"] if row["service"] else None, "cost": row["service"]["cost"] if row["service"] else None, "demo": row["service"]["is_demo"] if row["service"] else None} for row in latest_package["rows"]]}
    model_context = {"wedding": facts, "package": package_context, "planning": planning, "today": (timezone.localdate() if settings.USE_TZ else timezone.now().date()).isoformat()}
    guidance = find_guidance(text)
    grounding = "\nراهنمای پایه برای پاسخ به موضوع سؤال؛ متناسب با اطلاعات کاربر توضیح بده:\n" + guidance if guidance else ""
    messages = [{"role": "system", "content": SYSTEM_PROMPT + "\nاطلاعات معتبر (JSON):\n" + json.dumps(model_context, ensure_ascii=False) + grounding}]
    messages += [{"role": item["role"], "content": item["content"][:800]} for item in list(history)[-12:]]
    messages.append({"role": "user", "content": message})
    try:
        result = json.loads(ask_ollama(messages, schema=RESPONSE_SCHEMA))
        if not isinstance(result, dict) or result.get("intent") not in {"package", "advice", "memory", "chat"}:
            raise ValueError("Invalid model response")
        if not advice:
            model_updates = _validated_model_facts(result.get("facts", []), message, pending_field, facts)
            facts.update({key: value for key, value in model_updates.items() if key not in updates})
        if result["intent"] == "package" and not advice and wants_package:
            return _package_reply(facts)
        if result["intent"] == "memory" and re.search(r"یادت|حافظه|اطلاعات من", text):
            return Reply(_facts_summary(facts), facts, pending_field, {"mode": "ai"})
        reply_text = _safe_model_reply(result.get("reply"), latest_package)
        if guidance and (re.search(r"لطفا.*توضیح|آیا می خواهید|آیا می خواهی|منظورت.*چی|اطلاعات بیشتری.*بده", normalize_text(reply_text)) or (facts.get("budget") and re.search(r"بودجه.*(?:نامشخص|بدون تعیین|مشخص نیست)", normalize_text(reply_text)))):
            raise ValueError("Model evaded a clear grounded question")
        return Reply(reply_text, facts, pending_field, {"mode": "ai"})
    except (OllamaUnavailableError, OllamaModelError, ValueError, TypeError, KeyError):
        logger.info("Using local wedding guidance: model unavailable or response invalid")
        return Reply(local_advice(text), facts, pending_field, {"mode": "local", "notice": "پاسخ قابل استفاده‌ای از مدل دریافت نشد؛ این پاسخ از راهنمای آماده ارائه شده است."})


def _package_reply(facts, prefix=""):
    for field in QUESTIONS:
        if not facts.get(field):
            return Reply("حتماً، پکیج رو خودم برات می‌چینم. " + QUESTIONS[field], facts, field, {})
    stage = next_stage(facts)
    if stage:
        return Reply(prefix + BRIEF_QUESTIONS[stage], facts, stage, {"mode": "brief"})
    packages = build_package_variants(facts)
    package = packages[0]
    content = f"با توجه به نیازها و بودجه‌ات، {len(packages)} ترکیب متفاوت از خدمات ثبت‌شده آماده کردم."
    if len(packages) < 3:
        content += " برای شرایطت گزینه متفاوت بیشتری در محدوده بودجه پیدا نشد."
    if not package["complete"]:
        content += " چند بخش هنوز خدمت ثبت‌شده یا قیمت کافی ندارن؛ وضعیت و سهم بودجه‌شون رو مشخص کردم."
    return Reply(content, facts, "", {"package": package, "packages": packages, "mode": "catalog"})


def _economy_reply(facts, pending_field):
    from django.urls import reverse
    content = "عروسی اقتصادی یعنی بودجه رو روی چیزهایی خرج کنیم که برای شما ارزش دارن.\n۱. تا سه اولویت مشترک مثل غذای مناسب، عکاسی یا راحتی مهمان‌ها مشخص کنید.\n۲. امکانات اضافه، منوی شلوغ و دکور پراکنده رو بررسی کنید؛ اجاره لباس، گل فصلی و دعوت دیجیتال هم گزینه‌اند.\n۳. تعداد مهمان رو فقط با تصمیم خودتون تغییر بدید و ذخیره اضطراری رو نگه دارید.\n۴. قیمت نهایی، هزینه‌های اضافه و شرایط قرارداد رو قبل از بیعانه روشن کنید."
    if all(facts.get(key) for key in QUESTIONS):
        from weddings.economy import compare_economy
        result = compare_economy(facts, protected=facts.get("priorities", []), excluded=facts.get("excluded_categories", []))
        if result["comparable_count"] and result["comparable_saving"] > 0:
            content += f"\nبا همان تعداد مهمان و همان سقف بودجه، در {result['comparable_count']} دسته دارای قیمت در هر دو پیشنهاد، جمع اختلاف گزینه‌ها {result['comparable_saving']:,} تومان کمتر است. این اختلاف از دیتابیس محاسبه شده و تخفیف قطعی نیست؛ پوشش دسته‌ها را در بخش اقتصادی ببین."
        else:
            content += "\nدر داده‌های فعلی صرفه‌جویی عددی قابل اتکایی برای گزینه‌های مشترک پیدا نشد؛ برای کاهش هزینه عدد حدس نمی‌زنم."
    return Reply(content, facts, pending_field, {"mode": "economy", "economy_link": reverse("weddings:economy")})
