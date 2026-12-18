import cv2
import numpy as np


# ============================================================
# نقاط چهره
# ============================================================

FACE_OVAL = [
    10, 338, 297, 332, 284, 251, 389, 356, 454, 323,
    361, 288, 397, 365, 379, 378, 400, 377, 152, 148,
    176, 149, 150, 136, 172, 58, 132, 93, 234, 127,
    162, 21, 54, 103, 67, 109,
]

FOREHEAD_TOP = [10, 338, 297, 332, 284]
LEFT_EYEBROW_ANCHOR = 105
RIGHT_EYEBROW_ANCHOR = 334

OUTER_LIP = [
    61, 146, 91, 181, 84, 17, 314, 405, 321, 375,
    291, 409, 270, 269, 267, 0, 37, 39, 40, 185,
]

INNER_LIP = [
    78, 95, 88, 178, 87, 14, 317, 402, 318, 324,
    308, 415, 310, 311, 312, 13, 82, 81, 80, 191,
]

LEFT_EYEBROW = [70, 63, 105, 66, 107, 55, 65, 52, 53, 46]
RIGHT_EYEBROW = [336, 296, 334, 293, 300, 276, 283, 282, 295, 285]

LEFT_EYE_UPPER = [33, 246, 161, 160, 159, 158, 157, 173, 133]
LEFT_EYE_LOWER = [33, 7, 163, 144, 145, 153, 154, 155, 133]
RIGHT_EYE_UPPER = [263, 466, 388, 387, 386, 385, 384, 398, 362]
RIGHT_EYE_LOWER = [263, 249, 390, 373, 374, 380, 381, 382, 362]

LEFT_CHEEK_INNER = 50
LEFT_CHEEK_OUTER = 116
RIGHT_CHEEK_INNER = 280
RIGHT_CHEEK_OUTER = 345

EYE_PAIRS = (
    (LEFT_EYE_UPPER, LEFT_EYE_LOWER),
    (RIGHT_EYE_UPPER, RIGHT_EYE_LOWER),
)

ALL_EYE_INDEXES = (
    LEFT_EYE_UPPER + LEFT_EYE_LOWER +
    RIGHT_EYE_UPPER + RIGHT_EYE_LOWER
)

ALL_BROW_INDEXES = LEFT_EYEBROW + RIGHT_EYEBROW


# ============================================================
# ابزارهای کمکی
# ============================================================

def _hex_to_rgb(value, fallback=(180, 80, 90)):
    """تبدیل HEX به RGB. ورودی: رشته مثل '#B21F52' یا تاپل."""
    if isinstance(value, (tuple, list)) and len(value) == 3:
        return np.array(value, dtype=np.float32)
    if not isinstance(value, str):
        return np.array(fallback, dtype=np.float32)
    value = value.strip().lstrip("#")
    if len(value) != 6:
        return np.array(fallback, dtype=np.float32)
    try:
        return np.array([
            int(value[0:2], 16),
            int(value[2:4], 16),
            int(value[4:6], 16),
        ], dtype=np.float32)
    except ValueError:
        return np.array(fallback, dtype=np.float32)


def _extract_points(landmarks, indexes, width, height):
    result = []
    for index in indexes:
        if index >= len(landmarks):
            continue
        point = landmarks[index]
        if hasattr(point, "x"):
            x = float(point.x)
            y = float(point.y)
            if 0 <= x <= 1 and 0 <= y <= 1:
                x *= width
                y *= height
        else:
            x = float(point[0])
            y = float(point[1])
        xi = int(round(x))
        yi = int(round(y))
        if 0 <= xi < width and 0 <= yi < height:
            result.append([xi, yi])
    return np.asarray(result, dtype=np.int32)


def _poly_mask(shape, points, blur_sigma=0):
    mask = np.zeros(shape[:2], dtype=np.uint8)
    if len(points) < 3:
        return mask.astype(np.float32) / 255.0
    hull = cv2.convexHull(points)
    cv2.fillPoly(mask, [hull], 255, lineType=cv2.LINE_AA)
    if blur_sigma > 0:
        mask = cv2.GaussianBlur(mask, (0, 0), blur_sigma)
    return mask.astype(np.float32) / 255.0


def _points_mask(shape, points, blur_sigma=0):
    mask = np.zeros(shape[:2], dtype=np.uint8)
    if len(points) < 3:
        return mask.astype(np.float32) / 255.0
    cv2.fillPoly(
        mask, [points.reshape((-1, 1, 2))], 255,
        lineType=cv2.LINE_AA
    )
    if blur_sigma > 0:
        mask = cv2.GaussianBlur(mask, (0, 0), blur_sigma)
    return mask.astype(np.float32) / 255.0


def _radial_gradient(shape, cx, cy, rx, ry):
    """گرادیان شعاعی بیضوی برای رژگونه."""
    height, width = shape[:2]
    yy, xx = np.ogrid[:height, :width]
    distance = np.sqrt(
        ((xx - cx) / max(rx, 1.0)) ** 2
        + ((yy - cy) / max(ry, 1.0)) ** 2
    )
    gradient = np.clip(1.0 - distance, 0.0, 1.0)
    # منحنی smoothstep
    gradient = gradient * gradient * (3.0 - 2.0 * gradient)
    return gradient.astype(np.float32)


# ============================================================
# ترکیب رنگ در فضای LAB
# ============================================================

def _tint_lab(image, color_rgb, mask, strength, preserve_lightness=0.30):
    """
    ترکیب رنگ در LAB:
    - کانال L بین تصویر و رنگ ترکیب می‌شود.
    - کانال‌های A و B با رنگ هدف جایگزین می‌شوند.
    - preserve_lightness بالا = روشنایی بیشتر از تصویر اصلی.
    """
    if strength <= 0 or not np.any(mask):
        return image

    color_bgr = np.array(
        [color_rgb[2], color_rgb[1], color_rgb[0]], dtype=np.uint8
    )
    color_patch = np.full((1, 1, 3), color_bgr, dtype=np.uint8)
    color_lab = cv2.cvtColor(
        color_patch, cv2.COLOR_BGR2LAB
    ).astype(np.float32)[0, 0]

    source_lab = cv2.cvtColor(
        image.astype(np.uint8), cv2.COLOR_BGR2LAB
    ).astype(np.float32)

    target_l = (
        source_lab[..., 0] * preserve_lightness
        + color_lab[0] * (1.0 - preserve_lightness)
    )

    tinted_lab = np.empty_like(source_lab)
    tinted_lab[..., 0] = target_l
    tinted_lab[..., 1] = color_lab[1]
    tinted_lab[..., 2] = color_lab[2]

    tinted_bgr = cv2.cvtColor(
        np.clip(tinted_lab, 0, 255).astype(np.uint8),
        cv2.COLOR_LAB2BGR,
    ).astype(np.float32)

    alpha = np.clip(mask * strength, 0, 1)[..., None]
    return image * (1 - alpha) + tinted_bgr * alpha


def _multiply_lab(image, color_rgb, mask, strength):
    """Multiply ملایم برای ابروها."""
    if strength <= 0 or not np.any(mask):
        return image

    color_bgr = np.array(
        [color_rgb[2], color_rgb[1], color_rgb[0]], dtype=np.uint8
    )
    color_patch = np.full((1, 1, 3), color_bgr, dtype=np.uint8)
    color_lab = cv2.cvtColor(
        color_patch, cv2.COLOR_BGR2LAB
    ).astype(np.float32)[0, 0]

    source_lab = cv2.cvtColor(
        image.astype(np.uint8), cv2.COLOR_BGR2LAB
    ).astype(np.float32)

    darken = 1.0 - 0.5 * strength
    target_l = source_lab[..., 0] * darken

    tinted_lab = np.empty_like(source_lab)
    tinted_lab[..., 0] = target_l
    tinted_lab[..., 1] = color_lab[1] * 0.6 + source_lab[..., 1] * 0.4
    tinted_lab[..., 2] = color_lab[2] * 0.6 + source_lab[..., 2] * 0.4

    tinted_bgr = cv2.cvtColor(
        np.clip(tinted_lab, 0, 255).astype(np.uint8),
        cv2.COLOR_LAB2BGR,
    ).astype(np.float32)

    alpha = np.clip(mask * strength, 0, 0.85)[..., None]
    return image * (1 - alpha) + tinted_bgr * alpha


# ============================================================
# روتوش
# ============================================================

def _frequency_retouch(image, mask, strength):
    if strength <= 0:
        return image

    smooth1 = cv2.bilateralFilter(
        image.astype(np.uint8), d=11, sigmaColor=70, sigmaSpace=70,
    ).astype(np.float32)

    smooth2 = cv2.bilateralFilter(
        smooth1.astype(np.uint8), d=11, sigmaColor=70, sigmaSpace=70,
    ).astype(np.float32)

    cleaned = cv2.medianBlur(
        smooth2.astype(np.uint8), 5
    ).astype(np.float32)

    texture = image - cv2.GaussianBlur(image, (0, 0), 3)
    result = cleaned + texture * 0.35

    alpha = np.clip(mask * strength, 0, 0.85)[..., None]
    return image * (1 - alpha) + result * alpha


# ============================================================
# ماسک صورت با پوشش پیشانی
# ============================================================

def _face_mask_with_forehead(image_shape, landmarks, width, height):
    h, w = image_shape[:2]
    face_points = _extract_points(landmarks, FACE_OVAL, width, height)
    face_mask = _poly_mask(image_shape, face_points, 12)

    top_pts = _extract_points(landmarks, FOREHEAD_TOP, width, height)
    left_brow = _extract_points(
        landmarks, [LEFT_EYEBROW_ANCHOR], width, height
    )
    right_brow = _extract_points(
        landmarks, [RIGHT_EYEBROW_ANCHOR], width, height
    )
    anchors = [p for p in (left_brow, right_brow) if len(p)]

    if len(top_pts) >= 3:
        top_y = float(np.min(top_pts[:, 1]))
        if anchors:
            brow_anchor = float(np.mean([p[0][1] for p in anchors]))
            if brow_anchor > top_y:
                extension = int(round(0.35 * (brow_anchor - top_y)))
            else:
                extension = max(2, int(round(0.04 * h)))
        else:
            extension = max(2, int(round(0.04 * h)))

        extended = top_pts.copy().astype(np.float32)
        extended[:, 1] = np.clip(
            extended[:, 1] - extension, 0, h - 1
        )
        forehead_mask = _poly_mask(
            image_shape, extended.astype(np.int32), 18
        )
        face_mask = np.clip(face_mask + forehead_mask, 0, 1)

    return face_mask


# ============================================================
# خط چشم
# ============================================================

def _draw_eyeliner(image, upper_points, lower_points, color_rgb, strength, style="classic"):
    """خط چشم طبیعی: بالایی با ضخامت متغیر + زیرین خیلی نازک."""
    if strength <= 0:
        return image

    height, width = image.shape[:2]

    upper_mask = np.zeros((height, width), dtype=np.uint8)
    if len(upper_points) >= 3:
        ordered = upper_points
        eye_width = np.linalg.norm(ordered[-1] - ordered[0])
        thickness = max(1, int(round(eye_width * ({"thin": .018, "classic": .03, "thick": .06, "winged": .035}.get(style, .03)))))
        cv2.polylines(
            upper_mask, [ordered.reshape((-1, 1, 2))],
            False, 255, thickness, cv2.LINE_AA,
        )

    if style == "winged" and len(upper_points) >= 3:
        outer = upper_points[0].astype(np.float32)
        direction = upper_points[0].astype(np.float32) - upper_points[-1]
        direction /= max(np.linalg.norm(direction), 1)
        tip = outer + direction * eye_width * .28 + np.array([0, -eye_width * .10])
        cv2.line(upper_mask, tuple(outer.astype(int)), tuple(tip.astype(int)), 255, thickness, cv2.LINE_AA)

    upper_alpha_mask = cv2.GaussianBlur(
        upper_mask.astype(np.float32) / 255.0, (0, 0), 1.0
    )
    upper_alpha = np.clip(upper_alpha_mask * min(strength, 0.9), 0, 1)

    # خط زیرین نازک
    lower_alpha = np.zeros((height, width), dtype=np.float32)
    if len(lower_points) >= 3:
        lower_mask = np.zeros((height, width), dtype=np.uint8)
        ordered_l = lower_points
        cv2.polylines(
            lower_mask, [ordered_l.reshape((-1, 1, 2))],
            False, 255, 1, cv2.LINE_AA,
        )
        lower_soft = cv2.GaussianBlur(
            lower_mask.astype(np.float32) / 255.0, (0, 0), 0.8
        )
        lower_alpha = np.clip(lower_soft * 0.15, 0, 0.15)

    color_bgr = np.array(
        [color_rgb[2], color_rgb[1], color_rgb[0]], dtype=np.float32
    )
    color_layer = np.full_like(image, color_bgr, dtype=np.float32)

    alpha = np.clip(upper_alpha + lower_alpha, 0, 1)[..., None]
    return image * (1 - alpha) + color_layer * alpha


# ============================================================
# سایه چشم — فقط روی پلک بالا، بدون رسیدن به ابرو
# ============================================================

def _apply_eyeshadow(image, landmarks, width, height,
                     color_rgb, strength, face_mask):
    if strength <= 0:
        return image

    h, w = image.shape[:2]
    shadow_mask = np.zeros((h, w), dtype=np.float32)

    for upper_idx, brow_idx in (
        (LEFT_EYE_UPPER, LEFT_EYEBROW),
        (RIGHT_EYE_UPPER, RIGHT_EYEBROW),
    ):
        upper_pts = _extract_points(landmarks, upper_idx, width, height)
        brow_pts = _extract_points(landmarks, brow_idx, width, height)

        if len(upper_pts) < 3 or len(brow_pts) < 3:
            continue

        # 🔴 سقف سایه = پایین‌ترین نقطه ابرو (نه کل ابرو)
        # یعنی سایه حداکثر تا پایین ابرو می‌رسد، نه بیشتر.
        brow_bottom_y = float(np.max(brow_pts[:, 1]))

        # نقاط پلک بالا که بالای آن‌ها سایه می‌رود
        lid_pts = upper_pts.copy().astype(np.float32)

        # سقف سایه: ۷۰٪ فاصله بین پلک و پایین ابرو
        lid_top_y = float(np.min(upper_pts[:, 1]))
        ceiling = lid_top_y - 0.55 * (lid_top_y - brow_bottom_y)

        # محدود کردن نقاط به سقف
        lid_pts[:, 1] = np.clip(lid_pts[:, 1], ceiling, h - 1)

        # ساخت یک ناحیه بین پلک بالا و سقف
        top_edge = lid_pts.copy()
        top_edge[:, 1] = ceiling
        poly = np.vstack([lid_pts, top_edge[::-1]])

        lid_mask = _points_mask(
            image.shape, poly.astype(np.int32), blur_sigma=max(0.8, np.linalg.norm(upper_pts[-1] - upper_pts[0]) * 0.035)
        )
        shadow_mask = np.clip(shadow_mask + lid_mask, 0, 1)

    if not np.any(shadow_mask):
        return image

    # حذف خود چشم از ماسک
    eye_mask = np.zeros((h, w), dtype=np.float32)
    for eye_idx in (LEFT_EYE_UPPER + LEFT_EYE_LOWER,
                    RIGHT_EYE_UPPER + RIGHT_EYE_LOWER):
        pts = _extract_points(landmarks, eye_idx, width, height)
        if len(pts) >= 3:
            eye_mask = np.clip(
                eye_mask + _poly_mask(image.shape, pts, 6), 0, 1
            )
    shadow_mask = shadow_mask * (1.0 - eye_mask)

    # حذف ناحیه ابرو از ماسک سایه (اطمینان بیشتر)
    brow_mask = np.zeros((h, w), dtype=np.float32)
    for brow_idx in (LEFT_EYEBROW, RIGHT_EYEBROW):
        pts = _extract_points(landmarks, brow_idx, width, height)
        if len(pts) >= 3:
            brow_mask = np.clip(
                brow_mask + _poly_mask(image.shape, pts, 4), 0, 1
            )
    shadow_mask = shadow_mask * (1.0 - brow_mask)

    # محدود به ماسک صورت
    if face_mask is not None:
        shadow_mask = shadow_mask * np.clip(face_mask, 0, 1)

    return _tint_lab(
        image, color_rgb, shadow_mask, float(strength),
        preserve_lightness=0.55,
    )


# ============================================================
# ابرو
# ============================================================

def _eyebrow_hair_mask(image, landmarks, brow_pts, width, height):
    if len(brow_pts) < 3:
        return None

    tight = _points_mask(image.shape, brow_pts.astype(np.int32), 2)

    gray = cv2.cvtColor(
        np.clip(image, 0, 255).astype(np.uint8), cv2.COLOR_BGR2GRAY
    ).astype(np.float32)
    neighborhood = cv2.GaussianBlur(gray, (0, 0), 4)

    contrast = (neighborhood - gray) / 18.0
    contrast = np.clip(contrast, 0, 1)
    contrast = cv2.GaussianBlur(contrast, (0, 0), 1.5)

    return tight * contrast


# ============================================================
# برق لب
# ============================================================

def _add_lip_gloss(image, mask, opacity):
    if opacity <= 0:
        return image

    gray = cv2.cvtColor(
        image.astype(np.uint8), cv2.COLOR_BGR2GRAY
    )
    highlights = np.clip((gray.astype(np.float32) - 130) / 80, 0, 1)
    highlights = cv2.GaussianBlur(highlights, (0, 0), 5)

    alpha = (mask * highlights * opacity)[..., None]
    white = np.full_like(image, 255.0)
    return image * (1 - alpha) + white * alpha


# ============================================================
# تابع اصلی
# ============================================================

def apply_makeup(
    image_bgr,
    landmarks,
    use_retouch=False,
    retouch_strength=0.35,
    use_concealer=False,
    concealer_color="#D9B99F",
    concealer_opacity=0.18,
    use_foundation=False,
    foundation_color="#D29A78",
    foundation_opacity=0.0,
    use_eyebrow=False,
    eyebrow_color="#57372A",
    eyebrow_strength=0.22,
    lipstick_color="#B21F52",
    lipstick_strength=0.55,
    use_lip_gloss=False,
    lip_gloss_opacity=0.20,
    blush_color="#D66A76",
    blush_opacity=0.20,
    blush_spread=1.0,
    blush_softness=0.5,
    lipstick_finish="natural",
    use_eyeliner=False,
    eyeliner_color="#17120F",
    eyeliner_strength=0.40,
    eyeliner_style="classic",
    use_eyeshadow=False,
    eyeshadow_color="#8B5E52",
    eyeshadow_strength=0.30,
    **kwargs,
):
    if image_bgr is None or landmarks is None or len(landmarks) == 0:
        return image_bgr

    image = image_bgr.astype(np.float32).copy()
    height, width = image.shape[:2]

    # ماسک صورت با پیشانی
    face_mask = _face_mask_with_forehead(
        image.shape, landmarks, width, height
    )

    outer_pts = _extract_points(landmarks, OUTER_LIP, width, height)
    inner_pts = _extract_points(landmarks, INNER_LIP, width, height)
    exclude_masks = []
    for indexes in (LEFT_EYE_UPPER + LEFT_EYE_LOWER, RIGHT_EYE_UPPER + RIGHT_EYE_LOWER, LEFT_EYEBROW, RIGHT_EYEBROW, OUTER_LIP):
        points = _extract_points(landmarks, indexes, width, height)
        if len(points) >= 3:
            exclude_masks.append(_poly_mask(image.shape, points, max(1, min(width, height) * .003)))

    foundation_skin_mask = face_mask.copy()
    for em in exclude_masks:
        foundation_skin_mask = foundation_skin_mask * (1.0 - em)

    # ۱. روتوش
    if use_retouch:
        image = _frequency_retouch(
            image, foundation_skin_mask, float(retouch_strength)
        )

    # ۲. کرم پودر
    if use_foundation and foundation_opacity > 0:
        foundation_rgb = _hex_to_rgb(
            foundation_color, (210, 154, 120)
        )
        image = _tint_lab(
            image, foundation_rgb, foundation_skin_mask,
            min(float(foundation_opacity), 0.75),
            preserve_lightness=0.55,
        )

    # Soft, restrained coverage below each lower eyelid, excluding the eye.
    if use_concealer and concealer_opacity > 0:
        concealer_mask = np.zeros((height, width), dtype=np.float32)
        for upper_idx, lower_idx in EYE_PAIRS:
            upper = _extract_points(landmarks, upper_idx, width, height)
            lower = _extract_points(landmarks, lower_idx, width, height)
            if len(lower) < 3 or len(upper) < 3:
                continue
            span = float(np.linalg.norm(lower[-1] - lower[0]))
            center = lower.mean(axis=0)
            patch = _radial_gradient(image.shape, center[0], center[1] + span * .20, span * .62, span * .32)
            eye = _poly_mask(image.shape, np.vstack((upper, lower)), max(.7, span * .025))
            concealer_mask = np.maximum(concealer_mask, patch * (1 - eye))
        concealer_mask *= face_mask
        image = _tint_lab(image, _hex_to_rgb(concealer_color), concealer_mask,
                          min(float(concealer_opacity), .75), preserve_lightness=.60)

    # ۳. سایه چشم
    if use_eyeshadow and eyeshadow_strength > 0:
        eyeshadow_rgb = _hex_to_rgb(
            eyeshadow_color, (139, 94, 82)
        )
        image = _apply_eyeshadow(
            image, landmarks, width, height,
            eyeshadow_rgb, float(eyeshadow_strength), face_mask,
        )

    # ۴. رژ لب
    outer_mask = _points_mask(image.shape, outer_pts)
    inner_mask = _points_mask(image.shape, inner_pts)
    hard_lip_mask = np.clip(outer_mask - inner_mask, 0, 1)
    # Feather inward only; never color skin or the mouth opening.
    sigma = max(0.5, min(width, height) * 0.0015)
    lip_mask = cv2.GaussianBlur(hard_lip_mask, (0, 0), sigma) * hard_lip_mask

    if lipstick_strength > 0:
        lipstick_rgb = _hex_to_rgb(lipstick_color, (180, 30, 80))
        image = _tint_lab(
            image, lipstick_rgb, lip_mask,
            float(lipstick_strength),
            preserve_lightness={"matte": .70, "semi_matte": .78, "glossy": .85, "natural": .90}.get(lipstick_finish, .85),
        )

    if lipstick_finish == "glossy":
        image = _add_lip_gloss(image, lip_mask, .22)

    # ۵. برق لب
    if use_lip_gloss and lip_gloss_opacity > 0:
        image = _add_lip_gloss(
            image, lip_mask, float(lip_gloss_opacity)
        )

    # ۶. رژگونه — کوچک و ملایم روی استخوان گونه
    if blush_opacity > 0:
        blush_rgb = _hex_to_rgb(blush_color, (215, 105, 120))

        inner_p = _extract_points(
            landmarks, [LEFT_CHEEK_INNER], width, height
        )
        outer_p = _extract_points(
            landmarks, [LEFT_CHEEK_OUTER], width, height
        )
        inner_pr = _extract_points(
            landmarks, [RIGHT_CHEEK_INNER], width, height
        )
        outer_pr = _extract_points(
            landmarks, [RIGHT_CHEEK_OUTER], width, height
        )

        # 🔴 فاصله دو گوشه چشم برای مقیاس‌بندی
        left_eye_edge = _extract_points(
            landmarks, [33, 133], width, height
        )
        right_eye_edge = _extract_points(
            landmarks, [362, 263], width, height
        )

        if len(left_eye_edge) == 2 and len(right_eye_edge) == 2:
            eye_distance = float(np.linalg.norm(
                left_eye_edge.mean(axis=0) - right_eye_edge.mean(axis=0)
            ))
        else:
            eye_distance = width * 0.20

        # 🔴 رژگونه کوچک‌تر از قبل
        radius_x = max(3, int(eye_distance * 0.48 * blush_spread))
        radius_y = max(3, int(eye_distance * 0.32 * blush_spread))

        # 🔴 سقف opacity رژگونه
        blush_op = min(float(blush_opacity), 0.65)

        cheek_specs = (
            (inner_p, outer_p),
            (inner_pr, outer_pr),
        )

        for ip, op in cheek_specs:
            if not (len(ip) and len(op)):
                continue

            # مرکز روی استخوان گونه
            cx = 0.6 * float(ip[0][0]) + 0.4 * float(op[0][0])
            cy = 0.6 * float(ip[0][1]) + 0.4 * float(op[0][1])

            gradient = _radial_gradient(
                image.shape, cx, cy, radius_x, radius_y
            ) * face_mask

            gradient = np.power(gradient, 1.5 - float(blush_softness))

            # حذف ناحیه چشم از رژگونه
            for em in exclude_masks:
                gradient = gradient * (1.0 - em)

            image = _tint_lab(
                image, blush_rgb, gradient,
                blush_op,
                preserve_lightness=0.55,
            )

    # ۷. ابرو
    if use_eyebrow and eyebrow_strength > 0:
        eyebrow_rgb = _hex_to_rgb(eyebrow_color, (87, 55, 42))
        for brow_idx in (LEFT_EYEBROW, RIGHT_EYEBROW):
            brow_pts = _extract_points(
                landmarks, brow_idx, width, height
            )
            if len(brow_pts) >= 3:
                hair_mask = _eyebrow_hair_mask(
                    image, landmarks, brow_pts, width, height
                )
                if hair_mask is not None:
                    image = _multiply_lab(
                        image, eyebrow_rgb, hair_mask,
                        float(eyebrow_strength),
                    )

    # ۸. خط چشم
    if use_eyeliner and eyeliner_strength > 0:
        eyeliner_rgb = _hex_to_rgb(eyeliner_color, (23, 18, 15))
        for upper_idx, lower_idx in EYE_PAIRS:
            upper_pts = _extract_points(
                landmarks, upper_idx, width, height
            )
            lower_pts = _extract_points(
                landmarks, lower_idx, width, height
            )
            image = _draw_eyeliner(
                image, upper_pts, lower_pts,
                eyeliner_rgb, float(eyeliner_strength), eyeliner_style,
            )

    return np.clip(image, 0, 255).astype(np.uint8)