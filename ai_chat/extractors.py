"""Conservative Persian extraction: facts are updated only by statements, not hypotheticals."""
import re
from decimal import Decimal, InvalidOperation

from .budget import MAX_BUDGET, MAX_GUESTS

DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩يك", "01234567890123456789یک")
NUMBERS = {
    "صفر": 0, "یک": 1, "یه": 1, "دو": 2, "سه": 3, "چهار": 4,
    "پنج": 5, "شش": 6, "هفت": 7, "هشت": 8, "نه": 9, "ده": 10,
    "یازده": 11, "دوازده": 12, "سیزده": 13, "چهارده": 14, "پانزده": 15,
    "شانزده": 16, "هفده": 17, "هجده": 18, "نوزده": 19, "بیست": 20,
    "سی": 30, "چهل": 40, "پنجاه": 50, "شصت": 60, "هفتاد": 70,
    "هشتاد": 80, "نود": 90, "صد": 100, "یکصد": 100, "دویست": 200,
    "سیصد": 300, "چهارصد": 400, "پانصد": 500, "پونصد": 500,
    "ششصد": 600, "هفتصد": 700, "هشتصد": 800, "نهصد": 900,
}
COMMON_CITIES = ("تهران", "کرج", "اصفهان", "شیراز", "مشهد", "تبریز", "رشت", "قم", "یزد", "کرمان", "اهواز", "بوشهر", "ساری", "ارومیه", "قزوین", "همدان", "کرمانشاه", "سنندج", "بندرعباس", "زنجان", "گرگان", "اردبیل", "کیش", "ایلام", "بیرجند", "زاهدان", "شهرکرد", "یاسوج", "بجنورد", "اراک", "سمنان")
STYLE_KEYWORDS = ("سفید اروپایی", "نئوکلاسیک", "مینیمال", "مینی مال", "روستیک", "کلاسیک", "لوکس", "مدرن", "سنتی", "ساده", "باغی", "سلطنتی", "مجلل", "شیشه ای")
CATEGORY_WORDS = {
    "hall": ("تالار", "پذیرایی", "باغ تالار"),
    "salon": ("آرایشگاه", "آرایش", "میکاپ", "سالن زیبایی"),
    "photo": ("عکاسی", "عکاس", "عکس", "فیلمبرداری", "فیلم برداری", "فیلمبردار", "آتلیه"),
    "dress": ("لباس", "مزون"), "decor": ("گل آرایی", "گل", "دکور"),
    "music": ("موسیقی", "موزیک", "دی جی", "دیجی", "خواننده"),
    "transport": ("ماشین", "حمل ونقل"), "cake": ("کیک", "شیرینی"),
    "invitations": ("کارت دعوت", "دعوتنامه"),
}


def normalize_text(value):
    text = str(value).translate(DIGITS).replace("\u200c", " ").replace("٫", ".")
    text = re.sub(r"(?<=\d)[,٬](?=\d{3}(?:\D|$))", "", text)
    return re.sub(r"\s+", " ", text).strip()


def normalize_numbers(value):
    text = normalize_text(value)
    words = "|".join(sorted(NUMBERS, key=len, reverse=True))
    pattern = rf"(?<!\w)(?:{words})(?:\s+و\s+(?:{words}))*(?:\s+و\s+نیم)?(?!\w)"

    def convert(match):
        phrase = match.group()
        if phrase == "نه" and not re.match(r"\s*(?:نفر|مهمان|مهمون|میلیون|میلیارد|هزار|تومان|تومن)", text[match.end():]):
            return phrase
        return str(sum(NUMBERS.get(token, 0) for token in phrase.split()) + (0.5 if "نیم" in phrase else 0))

    text = re.sub(pattern, convert, text)
    return re.sub(r"(\d+)\s+و\s+نیم", r"\1.5", text)


def parse_amount(text):
    match = re.fullmatch(r"\s*([+-]?\d+(?:\.\d+)?)\s*(میلیارد|میلیون|هزار)?\s*(تومان\w*|تومن\w*|ریال\w*)?\s*", normalize_numbers(text))
    if not match:
        return None
    number, scale, currency = match.groups()
    try:
        amount = Decimal(number) * {None: 1, "هزار": 1000, "میلیون": 10**6, "میلیارد": 10**9}[scale]
        if currency and currency.startswith("ریال"):
            amount /= 10
        if amount == amount.to_integral_value() and 1 <= amount <= MAX_BUDGET:
            return int(amount)
    except InvalidOperation:
        pass
    return None


AMOUNT_PATTERN = r"[+-]?\d+(?:\.\d+)?\s*(?:میلیارد|میلیون|هزار)?\s*(?:تومان\w*|تومن\w*|ریال\w*)?"


def extract_budget(text):
    text = normalize_numbers(text)
    match = re.search(rf"(?:بودجه(?:\s*(?:کل|من|ما|ام|مون|م|مان))?|کل بودجه|پولم|پول من|هزینه کل)\s*(?:(?:رو|را|به|بکن|کن|بشه|برسه|حدود|حدودا|حدوداً|تقریبا|تقریباً|شد|شده|است|هست|فقط|دارم|:|،|=)\s*)*({AMOUNT_PATTERN})", text)
    if not match:
        match = re.search(rf"({AMOUNT_PATTERN})\s+(?:بودجه|پول)\s*(?:دارم|داریم|مراسم|عروسی)", text)
    return parse_amount(match.group(1)) if match else None


def extract_guest_count(text):
    text = normalize_numbers(text)
    patterns = (r"(?<![\d.\-])([+-]?\d+)\s*(?:تا\s*)?(?:نفر|مهمان|مهمون|میهمان|میهمون)(?!\w)", r"(?:تعداد\s*)?(?:مهمان|مهمون|میهمان|میهمون)(?:\s*(?:ها|هام|هامون|ام|امون|ا|م|مون))?\s*(?:حدود|حدودا|حدوداً|شد|شده|هستن|هستند|:|،|=)*\s*([+-]?\d+)")
    for pattern in patterns:
        matches = list(re.finditer(pattern, text))
        if matches:
            value = int(matches[-1].group(1))
            return value if 1 <= value <= MAX_GUESTS else None
    return None


def _negated(text, start, end):
    before, after = text[max(0, start-12):start], text[end:end+25]
    return bool(re.search(r"(?:نه|بدون)\s*$", before) or re.match(r"\s*(?:رو\s*)?(?:نمی\s*خوام|نمی\s*خواهم|نمیخوام|نمیخواهیم|نمی\s*خواهیم|حذف|نباشه|نداشته باشه|نداره|الزامی نیست|لازم نیست|نمی\s*خواد|مهم نیست|نیاز نیست)", after))


def extract_city(text, known_cities=()):
    text = normalize_text(text)
    text = text.replace("تهرون", "تهران")
    matches = []
    for city in set(COMMON_CITIES) | set(known_cities):
        for match in re.finditer(rf"(?<!\w){re.escape(normalize_text(city))}(?:ه)?(?!\w)", text):
            if not _negated(text, match.start(), match.end()):
                matches.append((match.start(), city))
    if matches:
        return max(matches)[1]
    explicit = re.search(r"(?:شهر(?:م|مون)?|مراسم(?:م|مون)? در)\s+([آ-ی]+)(?:\s|$)", text)
    if explicit and explicit.group(1) not in {"من", "ما", "در", "کدام", "چی", "چه", "کجا", "باشه", "است"}:
        return explicit.group(1)
    return None


def extract_requirements(text):
    text = normalize_text(text)
    updates = {}
    for field, pattern in {"require_parking": r"پارکینگ", "require_open_space": r"فضای باز|محوطه باز|باغی|باغ تالار"}.items():
        matches = list(re.finditer(pattern, text))
        if matches:
            match = matches[-1]
            if _negated(text, match.start(), match.end()):
                updates[field] = False
            elif not re.search(r"[؟?]|چه|چطور", text) or re.search(r"می\s*خوام|میخوام|ضروری|حتما|لازم", text):
                updates[field] = True
    return updates


def extract_style(text):
    text = normalize_text(text)
    if re.search(r"(?:سبک.*(?:فرقی نداره|فرقی ندارد|مهم نیست)|سبک خاصی ندارم|هر سبکی|بدون ترجیح)", text):
        return "بدون ترجیح"
    matches = []
    for style in STYLE_KEYWORDS:
        for match in re.finditer(rf"(?<!\w){re.escape(style)}(?!\w)", text):
            if not _negated(text, match.start(), match.end()):
                matches.append((match.start(), style))
    return max(matches)[1] if matches else None


def extract_updates(message, state, pending_field="", cities=()):
    text = normalize_numbers(message)
    # Comparative questions must not change the wedding profile.
    if re.search(r"(?<!\w)(?:اگه|اگر|فرض|مثلا|مثلاً)(?!\w)", text) or (re.search(r"[؟?]", text) and not re.search(r"(?:بودجه|مهمان|مهمون|مراسم|عروسی)(?:\s*من|م|مون)", text)):
        return {}, []
    updates, errors = {}, []
    for field, value in {
        "city": extract_city(text, cities), "budget": extract_budget(text),
        "guest_count": extract_guest_count(text), "style": extract_style(text),
    }.items():
        if value is not None:
            updates[field] = value
    requirements = extract_requirements(text)
    updates.update(requirements)
    for field, required in requirements.items():
        suffix = field.removeprefix("require_")
        # An explicit prohibition differs from simply having no preference.
        updates["forbid_" + suffix] = bool(not required and not re.search(r"مهم نیست|فرقی نداره|فرقی ندارد|الزامی نیست", text))
    if re.search(r"(?:\d+)\s*(?:نفر|مهمان|مهمون)", text) and "guest_count" not in updates:
        errors.append("تعداد مهمان باید بین ۱ و ۱۰۰٬۰۰۰ نفر باشه.")
    short = text.strip(" .!،؟?")
    if pending_field == "guest_count" and re.fullmatch(r"[+-]?\d+", short):
        value = int(short)
        if 1 <= value <= MAX_GUESTS:
            updates["guest_count"] = value
        else:
            errors.append("تعداد مهمان باید بین ۱ و ۱۰۰٬۰۰۰ نفر باشه.")
    if pending_field == "budget" and "budget" not in updates and re.fullmatch(AMOUNT_PATTERN, short):
        amount = parse_amount(short)
        if amount:
            updates["budget"] = amount
        else:
            errors.append("بودجه رو با یک مبلغ صحیح و مثبت به تومان بگو.")
    if pending_field == "city" and re.fullmatch(r"[آ-ی ]{2,50}", short) and not re.search(r"سلام|چطور|چرا|چیه|نمی|نمیدونم|نمی دونم", short):
        updates.setdefault("city", short)
    if re.search(r"بودجه\s*(?:من|کل|م|مون)?\s*[=:،]?\s*-?0(?:\s|$)|بودجه\s*(?:من|کل|م|مون)?\s*-\d", text):
        errors.append("بودجه باید بیشتر از صفر باشه؛ اطلاعات قبلیت رو نگه داشتم.")
    if re.search(r"(?<!\d)(?:0|-\d+)\s*(?:نفر|مهمان|مهمون)", text):
        errors.append("تعداد مهمان باید مثبت باشه؛ اطلاعات قبلیت رو نگه داشتم.")
    date_match = re.search(r"(?<!\d)(1[34]\d{2})[/-](\d{1,2})[/-](\d{1,2})(?!\d)", text)
    if date_match:
        import jdatetime
        try:
            year, month, day = map(int, date_match.groups())
            jdatetime.date(year, month, day)
            updates["wedding_date"] = f"{year:04d}/{month:02d}/{day:02d}"
        except ValueError:
            errors.append("تاریخ شمسی معتبر نیست؛ مثل ۱۴۰۶/۰۲/۲۰ بنویس.")
    excluded = list(state.get("excluded_categories", []))
    priorities = list(state.get("priorities", []))
    low_priorities = list(state.get("low_priorities", []))
    for category, words in CATEGORY_WORDS.items():
        for word in words:
            match = re.search(rf"(?<!\w){re.escape(word)}(?!\w)", text)
            if not match:
                continue
            after = re.split(r"[،,؛;]|\s+(?:ولی|اما|و)\s+", text[match.end():match.end()+45], maxsplit=1)[0]
            lower = bool(re.search(r"اهمیت\s*(?:کم|زیاد.*ندار)|کم\s*اهمیت|کمتر\s*مهم|مهم\s*نیست|اولویت\s*(?:پایین|کمتر)", after))
            if _negated(text, match.start(), match.end()) and not lower:
                if category not in excluded:
                    excluded.append(category)
            elif re.search(r"می\s*خوام|میخوام|لازم دارم", text[match.end():match.end()+25]) and category in excluded:
                excluded.remove(category)
            if lower:
                if category not in low_priorities:
                    low_priorities.append(category)
                if category in priorities:
                    priorities.remove(category)
            elif re.search(r"مهم|اولویت", after) and not re.search(r"\bاز\b", after) and not _negated(text, match.start(), match.end()):
                if category not in priorities:
                    priorities.append(category)
                if category in low_priorities:
                    low_priorities.remove(category)
    if excluded != state.get("excluded_categories", []):
        updates["excluded_categories"] = excluded
    if priorities != state.get("priorities", []):
        updates["priorities"] = priorities
    if low_priorities != state.get("low_priorities", []):
        updates["low_priorities"] = low_priorities
    limits = dict(state.get("category_limits", {}))
    for category, words in CATEGORY_WORDS.items():
        for word in words:
            match = re.search(rf"(?<!\w){re.escape(word)}\s*(?:رو|را|حداکثر|تا|فقط|حدود|بودجه اش|بودجه|:|=)*\s*(\d+(?:\.\d+)?\s*(?:میلیون|میلیارد|هزار|تومان\w*|تومن\w*|ریال\w*)\s*(?:تومان\w*|تومن\w*|ریال\w*)?)", text)
            if match:
                amount = parse_amount(match.group(1))
                if amount:
                    limits[category] = amount
            if re.search(rf"{re.escape(word)}.*(?:سقف نداره|بدون سقف|محدودیت نداره)", text):
                limits.pop(category, None)
    if limits != state.get("category_limits", {}):
        updates["category_limits"] = limits
    if re.search(r"ترجیح|دوست دارم|حساسیت دارم|(?<!\w)اسمم|(?<!\w)اسم من|(?<!\w)اسم نامزدم|(?<!\w)نام من|نمی پسندم", text):
        notes = list(state.get("notes", []))
        if message not in notes:
            updates["notes"] = (notes + [message[:500]])[-20:]
    return updates, errors
