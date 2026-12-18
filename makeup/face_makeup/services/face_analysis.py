"""Conservative, image-based makeup guidance; these are estimates, not diagnoses."""
import cv2
import numpy as np


def analyze_face(landmarks, image, style_preference=""):
    p = np.asarray(landmarks, dtype=np.float32)
    h, w = image.shape[:2]
    unavailable = {"paragraphs": [
        "جزئیات چهره برای یک تحلیل قابل اتکا کافی نیست.",
        "برای انتخاب سبک می‌توانید لایت، نود و اسموکی را شخصاً مقایسه کنید.",
        "تصویری واضح، روبه‌رو، بدون پوشش چهره و با نور یکنواخت انتخاب کنید."
    ], "reliable": False}
    if p.ndim != 2 or p.shape[0] <= 454 or p.shape[1] < 2 or not np.isfinite(p).all():
        return unavailable
    p = p[:, :2]
    dist = lambda a, b: float(np.linalg.norm(p[a] - p[b]))
    width, height = dist(234, 454), dist(10, 152)
    relevant = p[[10, 152, 234, 454, 33, 133, 263, 362, 61, 291]]
    if width < 100 or height < 100 or np.any(relevant[:,0] < 0) or np.any(relevant[:,0] >= w) or np.any(relevant[:,1] < 0) or np.any(relevant[:,1] >= h):
        return unavailable
    x0, y0 = np.maximum(np.floor(relevant.min(axis=0)).astype(int), 0)
    x1, y1 = np.minimum(np.ceil(relevant.max(axis=0)).astype(int) + 1, [w, h])
    crop = image[y0:y1, x0:x1]
    if crop.size == 0:
        return unavailable
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    brightness = float(np.mean(gray))
    sharpness = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    # Asymmetric nose-to-face-edge distances usually indicate a strong head turn.
    nose = p[1]
    left, right = np.linalg.norm(nose - p[234]), np.linalg.norm(nose - p[454])
    asymmetry = abs(left - right) / max(left + right, 1)
    problems = []
    if brightness < 35:
        problems.append("عکس بیش از حد تاریک است؛ روبه‌روی نور ملایم قرار بگیرید")
    elif brightness > 225:
        problems.append("عکس بیش از حد روشن است؛ نور مستقیم را کاهش دهید")
    if sharpness < 12:
        problems.append("جزئیات چهره تار است؛ لنز را تمیز و دوباره فوکوس کنید")
    if asymmetry > .25:
        problems.append("چرخش صورت نسبت به دوربین زیاد به نظر می‌رسد؛ مستقیم به لنز نگاه کنید")
    if problems:
        return {"paragraphs": [
            "برای پرهیز از برداشت نادرست، تحلیل نسبت‌ها در این عکس متوقف شد.",
            "؛ ".join(problems) + ".",
            "چهره را کامل و بدون پوشش، با نور یکنواخت ثبت کنید و دوباره پردازش کنید."
        ], "reliable": False, "quality": {"status": "نیاز به عکس بهتر", "issues": problems}}
    face_ratio = height / width
    jaw_ratio = dist(172, 397) / width
    lip_width = dist(61, 291) / width
    lip_fullness = dist(0, 17) / max(dist(61, 291), 1)
    eye_width = (dist(33, 133) + dist(263, 362)) / 2
    eye_open = (dist(159, 145) + dist(386, 374)) / 2 / max(eye_width, 1)
    brow_gap = (dist(105, 159) + dist(334, 386)) / 2 / width
    eye_spacing = dist(133, 362) / max(eye_width, 1)
    # Relative distances are normalized to face width; they are not a diagnosis.
    brow_angle = (abs(float(p[70,1]-p[107,1])) + abs(float(p[300,1]-p[336,1]))) / (2 * width)
    if face_ratio > 1.45:
        face = "کشیده‌تر"
    elif face_ratio < 1.18:
        face = "کوتاه‌تر و پهن‌تر"
    else:
        face = "متوازن در طول و عرض"
    jaw = "فک نسبتاً پهن" if jaw_ratio > .80 else "فک نسبتاً باریک"
    lid = "فضای محدودتر بین پلک و ابرو" if brow_gap < .10 else "فضای بیشتر بین پلک و ابرو"
    eye = "گشودگی کمتر چشم در این تصویر" if eye_open < .22 else "گشودگی بیشتر چشم در این تصویر"
    lip = "لب با ارتفاع نسبی بیشتر" if lip_fullness > .30 else "لب با ارتفاع نسبی کمتر"
    brow = "موقعیت تقریبی ابروها نسبت به پلک"
    # Sample small cheek patches; describe visible colour only, never claim undertone.
    samples = []
    radius = max(2, int(width * .025))
    for idx in (50, 280):
        x, y = np.rint(p[idx]).astype(int)
        patch = image[max(0,y-radius):min(h,y+radius), max(0,x-radius):min(w,x+radius)]
        if patch.size:
            samples.append(np.median(patch.reshape(-1,3), axis=0))
    skin = "ته‌رنگ و رنگ مناسب کرم‌پودر از این تصویر قابل تعیین مطمئن نیست"
    if len(samples) == 2:
        delta = np.linalg.norm(samples[0] - samples[1])
        if delta < 35 and 45 < brightness < 205:
            bgr = np.median(np.array(samples), axis=0)
            skin = "رنگ قابل مشاهده گونه‌ها در این نور روشن‌تر است" if np.mean(bgr) > 155 else "رنگ قابل مشاهده گونه‌ها در این نور متوسط تا تیره است"
    quality_notes = []
    if len(samples) == 2 and np.linalg.norm(samples[0] - samples[1]) >= 35:
        quality_notes.append("نور یا رنگ دو سمت گونه متفاوت است؛ تفسیر رنگ پوست محدود می‌شود.")
    if eye_open < .13:
        quality_notes.append("چشم‌ها در تصویر کم‌باز به نظر می‌رسند؛ درباره فرم چشم و فضای پلک با احتیاط نتیجه بگیرید.")
    if asymmetry > .14:
        quality_notes.append("چرخش خفیف صورت ممکن است اندازه‌های چپ و راست را تغییر دهد.")
    if not quality_notes:
        quality_notes.append("نور و وضوح برای برآوردهای تقریبی این تصویر مناسب‌اند؛ پوشش چهره و آرایش قبلی به‌طور خودکار تأیید نمی‌شوند.")
    eye_tip = ("سایه میانی را نزدیک خط مژه نگه دارید و لبه آن را کمی بالاتر محو کنید؛ خط چشم باریک باعث باقی‌ماندن فضای پلک می‌شود" if brow_gap < .10 else "یک رنگ میانی روی پلک و رنگ عمیق‌تر را در گوشه خارجی محو کنید؛ زیر قوس ابرو فضای خالی بگذارید")
    liner_tip = ("خط را از نیمه خارجی چشم شروع و دنباله را کوتاه نگه دارید" if eye_open < .22 else "خطی تدریجی از داخلی به خارجی بکشید و در صورت تمایل دنباله کوتاه اضافه کنید")
    spacing_tip = ("تمرکز تیرگی در گوشه خارجی می‌تواند چشم‌ها را کشیده‌تر نشان دهد" if eye_spacing < .9 else "رنگ میانی را کمی به گوشه داخلی نزدیک کنید و مرزها را محو کنید")
    lip_tip = ("رژ نیمه‌شفاف یا ساتن را از مرکز لب پخش کنید و خط طبیعی لب را نگه دارید" if lip_fullness > .30 else "خط لب همرنگ رژ را دقیق روی مرز طبیعی بکشید و پوشش متوسط را از مرکز محو کنید")
    cheek_tip = ("رژگونه را روی بخش بالایی گونه و در امتداد استخوان گونه به سمت شقیقه محو کنید" if face_ratio < 1.3 else "رژگونه را از مرکز گونه با حرکتی ملایم به سمت بیرون پخش کنید")
    brow_tip = "ابروها را در جهت رویش شانه کنید و فقط نقاط خالی را با خطوط کوتاه پر کنید؛ قوس، تراکم مو و فرم ابرو با این مدل به‌تنهایی قابل تشخیص دقیق نیست"
    if brow_gap < .10:
        recommendations = [
            {"name": "لایت اروپایی", "reason": "خط نازک و سایه کم‌حجم فضای پلک را حفظ می‌کند.", "preset": "light"},
            {"name": "نود", "reason": "رنگ‌های خنثی به آرایش روزانه و پوشش قابل تنظیم کمک می‌کنند.", "preset": "nude"},
            {"name": "اسموکی ملایم", "reason": "تیرگی نزدیک مژه بدون پر کردن تمام فضای پلک، چشم را برجسته می‌کند.", "preset": "smokey"},
        ]
    else:
        recommendations = [
            {"name": "ایرانی", "reason": "سایه متوسط، رژگونه ملایم و لب متعادل را ترکیب می‌کند.", "preset": "iranian"},
            {"name": "گلام", "reason": "فضای قابل مشاهده پلک برای ترکیب سایه روشن و تیره مناسب است.", "preset": "glam"},
            {"name": "نود", "reason": "رنگ‌های خنثی برای نتیجه سبک و قابل تنظیم انتخابی ساده هستند.", "preset": "nude"},
        ]
    # Style preference is supplied explicitly by the user, never inferred from a face.
    preferences = {
        "natural": {"name": "لایت اروپایی", "preset": "light", "reason": "بر اساس انتخاب شما برای جلوه ملایم و طبیعی."},
        "romantic": {"name": "عروس", "preset": "bridal", "reason": "بر اساس انتخاب شما برای رنگ‌های لطیف و جلوه رمانتیک."},
        "bold": {"name": "گلام", "preset": "glam", "reason": "بر اساس انتخاب شما برای آرایش برجسته‌تر."},
    }
    preferred = preferences.get(style_preference)
    if preferred:
        recommendations = [preferred] + [item for item in recommendations if item["preset"] != preferred["preset"]][:2]
    details = [
        {"title": "چشم و سایه", "text": eye_tip + ". " + spacing_tip + "."},
        {"title": "خط چشم", "text": liner_tip + "."},
        {"title": "ابرو", "text": brow_tip + "."},
        {"title": "گونه", "text": cheek_tip + "."},
        {"title": "لب", "text": lip_tip + "."},
        {"title": "کرم‌پودر و کانسیلر", "text": "رنگ کرم‌پودر را در نور روز روی خط فک و گردن امتحان کنید؛ برای زیر چشم، مقدار کمی کانسیلر نزدیک رنگ پوست را لایه‌لایه محو کنید. ته‌رنگ پوست، نوع پوست و میزان تیرگی زیر چشم با این روش تأیید نمی‌شوند."},
    ]
    observations = [
        {"title": "تناسب صورت", "value": f"{face_ratio:.2f}", "text": "نسبت ارتفاع به پهنای چهره در همین عکس؛ به تنهایی نام فرم صورت را تعیین نمی‌کند."},
        {"title": "فاصله چشم‌ها", "value": f"{eye_spacing:.2f}", "text": "فاصله گوشه‌های داخلی نسبت به عرض میانگین یک چشم؛ زاویه عکس بر آن اثر می‌گذارد."},
        {"title": "ارتفاع نسبی لب", "value": f"{lip_fullness:.2f}", "text": "ارتفاع نسبت به عرض لب در این حالت چهره؛ لبخند و باز بودن دهان نتیجه را تغییر می‌دهند."},
    ]
    plan = [
        {"title": "۱. آماده‌سازی و پوشش", "text": "در نور روز رنگ را روی خط فک امتحان کنید؛ پوشش را نازک از مرکز صورت آغاز و به سمت بیرون محو کنید. برای زیر چشم مقدار کمی کانسیلر اضافه کنید."},
        {"title": "۲. چشم", "text": eye_tip + "؛ " + liner_tip + "."},
        {"title": "۳. گونه و لب", "text": cheek_tip + "؛ " + lip_tip + "."},
        {"title": "۴. بررسی نهایی", "text": "مرزها را در نور طبیعی بررسی کنید و شدت رنگ را مطابق سلیقه و موقعیت تنظیم کنید. سلیقه و شخصیت افراد از روی عکس قابل تشخیص نیست؛ انتخاب خودتان معیار اصلی است."},
    ]
    styles = "؛ ".join(item["name"] + "، " + item["reason"] for item in recommendations)
    return {"paragraphs": [
        f"برداشت تقریبی از همین عکس: نسبت ارتفاع به عرض صورت {face_ratio:.2f} است و در تصویر {face} دیده می‌شود؛ این نسبت به تنهایی فرم هندسی قطعی صورت را مشخص نمی‌کند. فاصله گوشه‌های داخلی چشم حدود {eye_spacing:.2f} برابر عرض متوسط یک چشم است. {eye} و {lid} دیده می‌شود. {lip} ثبت شده است. حالت چهره، زاویه و آرایش موجود می‌توانند اندازه‌ها را تغییر دهند.",
        f"سه سبک پیشنهادی برای امتحان: {styles} با توجه به فاصله پلک و ابرو، {eye_tip}؛ برای لب، {lip_tip}.",
        f"پیشنهاد شخصی: {cheek_tip}؛ سپس {lip_tip}. برای پوست از پوشش کم شروع کنید و فقط در صورت نیاز لایه اضافه کنید. رنگ گونه فقط به نور همین عکس مربوط است؛ قبل و بعد را کنار هم مقایسه کنید."
    ], "reliable": True, "details": details, "observations": observations, "plan": plan, "quality": {"status": "قابل بررسی با محدودیت", "issues": quality_notes}, "recommendations": recommendations}
