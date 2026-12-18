"""Collect explicit package choices without asking a language model to invent them."""
import re

from .budget import FA_LABELS
from .extractors import CATEGORY_WORDS, normalize_text

STAGES = ("brief_services", "brief_features", "brief_priorities", "brief_lower")
KEYS = tuple(CATEGORY_WORDS)
QUESTIONS = {
    "brief_services": "برای پکیج چه خدماتی می‌خوای و کدوم‌ها رو نمی‌خوای؟ می‌تونی بگی «همه»، «همه به‌جز موسیقی» یا مثلاً «فقط تالار، آرایشگاه و عکاسی». دسته‌ها: تالار و پذیرایی، آرایشگاه، عکاسی، لباس، گل‌آرایی، موسیقی، ماشین، کیک و کارت دعوت.",
    "brief_features": "چه امکانات یا شرایطی حتماً باشه و چه چیزهایی نباشه؟ مثلاً پارکینگ یا فضای باز، و سبک دلخواهت رو بگو. اگر شرط خاصی نداری بگو «شرط خاصی ندارم». پارکینگ و فضای باز تالار در جستجو بررسی می‌شن؛ بقیه جزئیات رو برای استعلام نگه می‌دارم.",
    "brief_priorities": "کدوم خدمات برای شما مهم‌ترند و دوست داری سهم بیشتری از بودجه داشته باشند؟ اسم دسته‌ها رو بگو، یا اگر تفاوتی ندارن بگو «همه یکسان».",
    "brief_lower": "کدوم خدمات اهمیت کمتری دارن و می‌تونم سهم بودجه‌شون رو کمتر کنم؟ اسمشون رو بگو؛ اگر موردی نیست بگو «هیچ‌کدام».",
}


def categories(text):
    text = normalize_text(text)
    return [key for key, words in CATEGORY_WORDS.items() if any(re.search(rf"(?<!\w){re.escape(normalize_text(word))}(?!\w)", text) for word in words)]


def _none(text):
    return bool(re.search(r"هیچ|فرقی نداره|فرقی ندارد|یکسان|برابر|همه مهم|شرط خاصی ندار|موردی نیست|مهم نیست|ندارم|نداره", text))


def next_stage(facts):
    brief = facts.get("package_brief") or {}
    return next((stage for stage in STAGES if not brief.get(stage)), "")


def apply_answer(message, facts, stage):
    """Return (updated facts, error); an error never completes a step."""
    text = normalize_text(message).strip(" .!،؟?")
    result = dict(facts)
    brief = dict(result.get("package_brief") or {})
    if stage == "brief_services":
        positive, negative = set(), set()
        for clause in re.split(r"[،,؛;]|\s+(?:اما|ولی|و نه|و فقط)\s+|(?<=میخوام)\s+و\s+|(?<=می خوام)\s+و\s+", text):
            found = set(categories(clause))
            if re.search(r"نمی\s*خوا|نمیخوام|نمیخواه|نباش|لازم نیست|نیاز نیست|حذف|بدون|به جز|بجز|غیر از|نه\s*$", clause):
                negative.update(found)
            else:
                positive.update(found)
        all_services = bool(re.search(r"همه|تمام|کامل", text))
        if all_services:
            chosen = set(KEYS) - negative
        elif positive:
            chosen = positive - negative
        else:
            return result, "برای اینکه چیزی رو بی‌اجازه حذف نکنم، خدمات موردنیازت رو هم بگو؛ مثلاً «همه به‌جز موسیقی» یا «فقط تالار و عکاسی»."
        if not chosen:
            return result, "حداقل یک خدمت برای پکیج انتخاب کن."
        result["excluded_categories"] = [key for key in KEYS if key not in chosen]
        result["priorities"] = [key for key in result.get("priorities", []) if key in chosen]
        result["low_priorities"] = [key for key in result.get("low_priorities", []) if key in chosen]
    elif stage == "brief_features":
        if len(text) < 2:
            return result, "امکانات موردنیازت رو بگو، یا بنویس «شرط خاصی ندارم»."
        if re.fullmatch(r"نمی\s*دونم|نمیدونم|نمی\s*دانم|نمی دانم", text):
            return result, "اشکالی نداره؛ اگر شرطی نداری بگو «شرط خاصی ندارم»، یا هر چیزی برات مهمه رو به زبان خودت بنویس."
        if re.search(r"شرط خاصی ندار|هیچ شرط|هیچ امکانات خاصی", text):
            for name in ("parking", "open_space"):
                result["require_"+name] = False
                result["forbid_"+name] = False
        clauses = re.split(r"[،,؛;]|\s+(?:ولی|اما)\s+|\s+و\s+(?=(?:پارکینگ|فضای باز|محوطه باز|باغ تالار))", text)
        for name, pattern in (("parking", r"پارکینگ"), ("open_space", r"فضای باز|محوطه باز|باغ تالار")):
            matching = [clause for clause in clauses if re.search(pattern, clause)]
            if matching:
                vicinity = matching[-1]
                if re.search(r"مهم نیست|فرقی نداره|الزامی نیست", vicinity):
                    result["require_"+name] = False
                    result["forbid_"+name] = False
                elif re.search(r"بدون|نه\s|نمی\s*خوا|نمیخوام|نباش|نداشته|نداره|لازم نیست|نیاز نیست", vicinity):
                    result["require_"+name] = False
                    result["forbid_"+name] = True
                else:
                    result["require_"+name] = True
                    result["forbid_"+name] = False
        no_conditions = re.fullmatch(r"(?:شرط خاصی ندارم|هیچ شرطی ندارم|هیچ امکانات خاصی نمیخوام|فرقی نداره|مهم نیست)", text)
        brief["features"] = "" if no_conditions else message.strip()[:500]
    elif stage in {"brief_priorities", "brief_lower"}:
        selected = categories(text)
        if stage == "brief_lower" and re.fullmatch(r"همون|همین|همون ها|همین ها", text) and result.get("low_priorities"):
            selected = list(result["low_priorities"])
        excluded = set(result.get("excluded_categories", []))
        invalid = [key for key in selected if key in excluded]
        if invalid:
            return result, "این خدمات در انتخابت نبودند: " + "، ".join(FA_LABELS[key] for key in invalid) + ". اولویت رو از خدمات انتخاب‌شده بگو، یا «هیچ‌کدام» بنویس."
        if not selected and not _none(text):
            return result, "نام خدمات موردنظرت رو بگو؛ اگر تفاوتی ندارن بنویس «هیچ‌کدام»."
        if stage == "brief_priorities":
            high, low = [], []
            for clause in re.split(r"[،,؛;]|\s+(?:اما|ولی)\s+", text):
                mentioned = categories(clause)
                if len(mentioned) > 1 and re.search(r"\bاز\b.*مهم", clause):
                    return result, "برای اینکه ترتیب رو اشتباه نفهمم، اول اسم بخش‌های مهم‌تر رو جدا بنویس؛ بعد بخش‌های کم‌اهمیت‌تر رو می‌پرسم."
                is_lower = re.search(r"اهمیت\s*(?:کم|زیاد.*ندار)|کم\s*اهمیت|کمتر\s*مهم|مهم\s*نیست|اولویت\s*(?:پایین|کمتر)", clause)
                target = low if is_lower else high
                target.extend(key for key in mentioned if key not in target)
            if set(high) & set(low):
                return result, "یک بخش هم مهم‌تر و هم کم‌اهمیت‌تر گفته شده؛ لطفاً اولویت اون رو روشن کن."
            result["priorities"] = high
            result["low_priorities"] = low
        else:
            overlap = [key for key in selected if key in result.get("priorities", [])]
            if overlap:
                return result, "این بخش رو قبلاً مهم‌تر انتخاب کردی: " + "، ".join(FA_LABELS[key] for key in overlap) + ". برای اهمیت کمتر بخش دیگری بگو یا «هیچ‌کدام» بنویس."
            result["low_priorities"] = selected
    else:
        return result, "مرحله انتخاب مشخص نیست؛ دوباره درخواست پکیج بده."
    brief[stage] = True
    result["package_brief"] = brief
    return result, ""
