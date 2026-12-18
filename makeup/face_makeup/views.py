import base64
from pathlib import Path

import cv2
import numpy as np

from django.conf import settings
from django.http import JsonResponse, Http404
from django.shortcuts import render
from django.views.decorators.http import require_http_methods

from .services.face_detector import get_face_detector
from .services.makeup_renderer import apply_makeup
from .services.catalog import PRODUCTS, CATEGORIES, SOURCE, BRANDS
from .services.face_analysis import analyze_face
from .services.salons import SALONS
from .services.style_gallery import STYLE_GALLERIES


ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
MAX_FILE_SIZE = 10 * 1024 * 1024
MAX_DIMENSION = 1800


# Each look replaces all relevant settings so previous selections cannot leak in.
PRESETS = {
    "iranian": ("ایرانی", "متعادل و ظریف", "#a9495c", "#cc7880", "#a27667", .52, .32, .38, .38),
    "russian": ("روسی", "چشم‌های برجسته و لب مشخص", "#a84259", "#ce7c86", "#78536b", .60, .29, .60, .56),
    "arabic": ("عربی", "سایه عمیق و خط چشم قوی", "#98414b", "#bf7267", "#513b3d", .55, .32, .78, .85),
    "gulf": ("خلیجی", "رنگ‌های گرم و چشم برجسته", "#a45140", "#d17b60", "#8b583e", .58, .39, .70, .76),
    "light": ("لایت اروپایی", "رنگ‌های ملایم و طبیعی", "#b36e72", "#d39491", "#b59a8b", .30, .18, .22, .18),
    "korean": ("کره‌ای", "رنگ‌های لطیف و لب شفاف", "#d06c7b", "#e69598", "#cc9d92", .40, .30, .28, .20),
    "glam": ("گلام", "آرایش مجلسی برجسته", "#a52f4b", "#c06c79", "#72545e", .74, .40, .68, .75),
    "smokey": ("اسموکی", "سایه دودی و لب ملایم", "#ad7475", "#c88883", "#514d55", .38, .25, .88, .72),
    "nude": ("نود", "رنگ‌های خنثی و نزدیک به پوست", "#a9796e", "#bb887b", "#a58a7b", .35, .23, .32, .25),
    "bridal": ("عروس", "آرایش متعادل و مناسب مراسم", "#b75d6e", "#d48588", "#9a7774", .58, .34, .52, .52),
}


# Descriptions and gallery image slots can be replaced independently for each look.
STYLE_DESCRIPTIONS = {
    "iranian": "ترکیبی متعادل از پوشش پوست، چشم‌های تعریف‌شده و رنگ لب هماهنگ؛ شدت و رنگ‌ها را می‌توان متناسب با مراسم تغییر داد.",
    "russian": "در برداشت رایج از میکاپ روسی، پوست یکدست و لایه‌بندی سایه با لب‌های مشخص ترکیب می‌شوند؛ نتیجه می‌تواند لطیف یا پررنگ باشد.",
    "arabic": "در این سبک تأکید بیشتری بر قاب چشم، سایه عمیق و خط چشم دیده می‌شود؛ رنگ لب می‌تواند تعادل موردنظر شما را ایجاد کند.",
    "gulf": "رنگ‌های گرم، سایه لایه‌لایه و چشم‌های برجسته از انتخاب‌های رایج این سبک‌اند و میزان شدت آن قابل تغییر است.",
    "light": "پوشش سبک، رنگ‌های ملایم و مرزهای محوشده، جلوه‌ای ساده و ظریف برای استفاده روزانه یا مراسم می‌سازند.",
    "korean": "پوست درخشان، رنگ‌های لطیف و لب با جلوه شفاف از انتخاب‌های شناخته‌شده این سبک هستند.",
    "glam": "چشم‌های تعریف‌شده، پوشش قابل تنظیم و رنگ لب هماهنگ، انتخابی چشمگیر برای یک آرایش مجلسی هستند.",
    "smokey": "سایه از نزدیکی خط مژه به سمت بیرون به‌تدریج محو می‌شود؛ رنگ دودی می‌تواند قهوه‌ای، خاکستری یا رنگ دلخواه شما باشد.",
    "nude": "طیف‌های خنثی و نزدیک به رنگ طبیعی پوست و لب با هم ترکیب می‌شوند؛ نود برای هر فرد می‌تواند رنگ متفاوتی داشته باشد.",
    "bridal": "آرایش عروس می‌تواند از بسیار ملایم تا برجسته طراحی شود و با لباس، نور محیط و ترجیح فرد هماهنگ شود.",
}


def home_page(request):
    styles = [{"key": key, "name": values[0], "description": values[1], "position": i % 3}
              for i, (key, values) in enumerate(PRESETS.items())]
    return render(request, "face_makeup/home.html", {"styles": styles})


def style_page(request, style):
    if style not in PRESETS:
        raise Http404("Style not found")
    gallery = STYLE_GALLERIES[style]
    return render(request, "face_makeup/style.html", {
        "style_key": style, "style_name": PRESETS[style][0],
        "description": STYLE_DESCRIPTIONS[style], "gallery": gallery,
    })

def _presets():
    presets = {}
    for key, (name, description, lip, blush, shadow, ls, bs, ss, liner) in PRESETS.items():
        presets[key] = {"name": name, "description": description,
            "lipstick_color": lip, "lipstick_strength": ls,
            "blush_color": blush, "blush_opacity": bs,
            "use_eyeshadow": True, "eyeshadow_color": shadow, "eyeshadow_strength": ss,
            "use_eyeliner": True, "eyeliner_color": "#21191a", "eyeliner_strength": liner,
            "use_lip_gloss": key == "korean", "lip_gloss_opacity": .2,
            "use_retouch": False, "use_foundation": False, "use_eyebrow": False,
            "blush_spread": 1.0, "blush_softness": .5,
            "lipstick_finish": "glossy" if key == "korean" else "matte" if key in {"arabic", "smokey"} else "semi_matte",
            "eyeliner_style": "winged" if key in {"arabic", "gulf", "glam"} else "thin" if key in {"light", "korean", "nude"} else "classic"}
    return presets


def upload_page(request):
    return render(request, "face_makeup/upload.html", {"makeup_presets": _presets()})


def shop_page(request):
    category = request.GET.get("category", "")
    brand = request.GET.get("brand", "")
    products = [product for product in PRODUCTS if (not category or product["category"] == category) and (not brand or product["brand"] == brand)]
    return render(request, "face_makeup/shop.html", {"products": products, "categories": CATEGORIES, "selected_category": category, "selected_brand": brand, "brands": BRANDS, "source": SOURCE})


def salons_page(request):
    style = request.GET.get("style", "")
    if style not in PRESETS:
        style = ""
    salons = [salon for salon in SALONS if not style or salon["style"] == style]
    return render(request, "face_makeup/salons.html", {
        "salons": salons, "presets": PRESETS, "selected_style": style,
        "selected_name": PRESETS[style][0] if style else "",
    })


def salon_detail(request, salon_id):
    salon = next ( (item for item in SALONS if item["id"] == salon_id), None)
    if salon is None:
        raise Http404("Salon not found")
    return render(request, "face_makeup/salon_detail.html", {"salon": salon})


def _to_bool(value, default=False):
    if value is None:
        return default
    return str(value).strip().lower() in {"1", "true", "yes", "on", "checked"}


def _to_float(value, default=0.0, minimum=0.0, maximum=1.0):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    if not np.isfinite(number):
        return default
    return float(np.clip(number, minimum, maximum))


def _color(value, default):
    """اعتبارسنجی ساده رنگ HEX."""
    if not isinstance(value, str):
        return default
    value = value.strip()
    if len(value) != 7 or not value.startswith("#"):
        return default
    try:
        int(value[1:], 16)
    except ValueError:
        return default
    return value


def resize_image_if_needed(image_bgr):
    height, width = image_bgr.shape[:2]
    largest_side = max(height, width)
    if largest_side <= MAX_DIMENSION:
        return image_bgr
    scale = MAX_DIMENSION / float(largest_side)
    return cv2.resize(
        image_bgr,
        (max(1, int(width * scale)), max(1, int(height * scale))),
        interpolation=cv2.INTER_AREA,
    )


@require_http_methods(["POST"])
def process_makeup(request):
    uploaded_file = request.FILES.get("image")

    if uploaded_file is None:
        return JsonResponse(
            {"success": False, "error": "تصویری ارسال نشده است."},
            status=400,
        )

    if uploaded_file.size <= 0:
        return JsonResponse(
            {"success": False, "error": "فایل تصویر خالی است."},
            status=400,
        )

    if uploaded_file.size > MAX_FILE_SIZE:
        return JsonResponse(
            {"success": False, "error": "حجم تصویر نباید بیشتر از ۱۰ مگابایت باشد."},
            status=400,
        )

    extension = Path(uploaded_file.name).suffix.lower()
    if extension not in ALLOWED_EXTENSIONS:
        return JsonResponse(
            {"success": False, "error": "فرمت تصویر مجاز نیست."},
            status=400,
        )

    try:
        file_bytes = uploaded_file.read()
        image_array = np.frombuffer(file_bytes, dtype=np.uint8)
        image_bgr = cv2.imdecode(image_array, cv2.IMREAD_COLOR)
    except Exception:
        return JsonResponse(
            {"success": False, "error": "خطا هنگام خواندن فایل تصویر."},
            status=400,
        )

    if image_bgr is None:
        return JsonResponse(
            {"success": False, "error": "تصویر قابل خواندن نیست."},
            status=400,
        )

    image_bgr = resize_image_if_needed(image_bgr)

    try:
        detector = get_face_detector()
        landmarks = detector.detect(image_bgr)
    except Exception as error:
        return JsonResponse(
            {"success": False, "error": f"خطا در تشخیص چهره: {error}"},
            status=500,
        )

    if landmarks is None:
        return JsonResponse(
            {"success": False, "error": "چهره پیدا نشد. عکس روبه‌رو و واضح انتخاب کنید."},
            status=422,
        )

    # ─── دریافت پارامترها ───
    params = {
        "use_concealer": _to_bool(request.POST.get("use_concealer")),
        "concealer_color": _color(request.POST.get("concealer_color"), "#D9B99F"),
        "concealer_opacity": _to_float(request.POST.get("concealer_opacity"), .50, 0, .75),
        "lipstick_finish": request.POST.get("lipstick_finish") if request.POST.get("lipstick_finish") in {"natural", "matte", "semi_matte", "glossy"} else "natural",
        "blush_spread": _to_float(request.POST.get("blush_spread"), 1.0, .5, 1.5),
        "blush_softness": _to_float(request.POST.get("blush_softness"), .5),
        "eyeliner_style": request.POST.get("eyeliner_style") if request.POST.get("eyeliner_style") in {"thin", "classic", "thick", "winged"} else "classic",
        # روتوش
        "use_retouch": _to_bool(request.POST.get("use_retouch")),
        "retouch_strength": _to_float(
            request.POST.get("retouch_strength"), 0.35, 0.0, 0.72
        ),

        # کرم پودر
        "use_foundation": _to_bool(request.POST.get("use_foundation")),
        "foundation_color": _color(
            request.POST.get("foundation_color"), "#D29A78"
        ),
        "foundation_opacity": _to_float(
            request.POST.get("foundation_opacity"), 0.12, 0.0, 0.75
        ),

        # رژ لب
        "lipstick_color": _color(
            request.POST.get("lipstick_color"), "#B21F52"
        ),
        "lipstick_strength": _to_float(
            request.POST.get("lipstick_strength"), 0.55, 0.0, 1.0
        ),

        # برق لب
        "use_lip_gloss": _to_bool(request.POST.get("use_lip_gloss")),
        "lip_gloss_opacity": _to_float(
            request.POST.get("lip_gloss_opacity"), 0.20, 0.0, 1.0
        ),

        # رژگونه
        "blush_color": _color(
            request.POST.get("blush_color"), "#D66A76"
        ),
        "blush_opacity": _to_float(
            request.POST.get("blush_opacity"), 0.30, 0.0, 1.0
        ),

        # ابرو
        "use_eyebrow": _to_bool(request.POST.get("use_eyebrow")),
        "eyebrow_color": _color(
            request.POST.get("eyebrow_color"), "#57372A"
        ),
        "eyebrow_strength": _to_float(
            request.POST.get("eyebrow_strength"), 0.22, 0.0, 1.0
        ),

        # خط چشم
        "use_eyeliner": _to_bool(request.POST.get("use_eyeliner")),
        "eyeliner_color": _color(
            request.POST.get("eyeliner_color"), "#17120F"
        ),
        "eyeliner_strength": _to_float(
            request.POST.get("eyeliner_strength"), 0.40, 0.0, 1.0
        ),

        # سایه چشم
        "use_eyeshadow": _to_bool(request.POST.get("use_eyeshadow")),
        "eyeshadow_color": _color(
            request.POST.get("eyeshadow_color"), "#8B5E52"
        ),
        "eyeshadow_strength": _to_float(
            request.POST.get("eyeshadow_strength"), 0.30, 0.0, 1.0
        ),
    }

    try:
        result_bgr = apply_makeup(
            image_bgr=image_bgr,
            landmarks=landmarks,
            **params,
        )
    except Exception as error:
        return JsonResponse(
            {"success": False, "error": f"خطا در اعمال میکاپ: {error}"},
            status=500,
        )

    if result_bgr is None:
        return JsonResponse(
            {"success": False, "error": "خروجی میکاپ تولید نشد."},
            status=500,
        )

    # Return the result in the response rather than keeping user photos on disk.
    success, encoded = cv2.imencode(
        ".jpg", result_bgr, [int(cv2.IMWRITE_JPEG_QUALITY), 95]
    )
    if not success:
        return JsonResponse(
            {"success": False, "error": "تبدیل تصویر خروجی ناموفق بود."},
            status=500,
        )
    image_url = "data:image/jpeg;base64," + base64.b64encode(encoded.tobytes()).decode("ascii")

    analysis = analyze_face(landmarks, image_bgr, request.POST.get("style_preference", ""))
    examples = []
    if _to_bool(request.POST.get("include_style_examples")) and analysis.get("reliable"):
        presets = _presets()
        for item in analysis.get("recommendations", [])[:3]:
            preset = presets.get(item.get("preset"))
            if not preset:
                continue
            example = apply_makeup(image_bgr=image_bgr, landmarks=landmarks, **preset)
            ok, buf = cv2.imencode(".jpg", example, [int(cv2.IMWRITE_JPEG_QUALITY), 85])
            if ok:
                examples.append({**item, "image_url": "data:image/jpeg;base64," + base64.b64encode(buf.tobytes()).decode("ascii")})
    return JsonResponse({"success": True, "image_url": image_url, "analysis": analysis, "style_examples": examples})
