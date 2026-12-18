"""Callista shades sampled from the manufacturer's 2024 catalogue, page 29."""
SOURCE = "https://callistabeauty.co/wp-content/uploads/2024-CALLISTA-KATALOG_WEB.pdf"
CATEGORIES = (("lipstick", "رژ لب"), ("blush", "رژگونه"), ("eyeshadow", "سایه چشم"), ("foundation", "کرم‌پودر"), ("concealer", "کانسیلر"))
SHADES = (
    ("501", "Our Juliet", "#B65047"), ("502", "My Empire", "#CB4F38"),
    ("503", "Table For Two", "#9E6E6B"), ("504", "That Rose", "#7F3B4C"),
    ("505", "Show Business", "#B53167"), ("506", "Hot Girl Summer", "#C41F2A"),
    ("507", "Kiss Me More", "#864A4A"), ("508", "Call Jimmy", "#D0374E"),
    ("509", "Ruby Reign", "#691710"), ("510", "Midnight Mulberry", "#4B1F24"),
)
PRODUCTS = tuple({"id": "callista-" + code, "brand": "Callista", "name": "All About Color Matte Lipstick", "code": code, "shade": name, "color": color, "category": "lipstick", "finish": "مات", "description": "رژ لب جامد با جلوه مات؛ حجم ۴ گرم", "image": "face_makeup/images/callista-all-about-color.png", "source": SOURCE} for code, name, color in SHADES)

FOUNDATION_SHADES = (
    ("200", "Beige", "#E1BA92"), ("210", "Cashmere Beige", "#D0AA83"),
    ("220", "Natural Beige", "#E5BB91"), ("221", "Porcelain", "#DDC1A7"),
    ("230", "Medium Beige", "#D5A574"), ("232", "Light Beige", "#D1AD88"),
    ("240", "Honey Beige", "#C99B6E"), ("250", "Sand", "#C5976F"),
)
CONCEALER_SHADES = (
    ("01", "Ivory", "#EBCEB4"), ("02", "Beige", "#E7C7A3"), ("03", "Sand", "#E0C39B"),
    ("10", "Light Sand", "#E1C39B"), ("20", "Sand", "#E6C6A3"), ("30", "Soft Sand", "#E0C39B"),
    ("40", "Porcelain", "#D7B19C"), ("50", "Light Beige", "#D8B098"), ("60", "Beige", "#D2A891"),
)

def _shades(category, name, shades, finish, description, image, page):
    return tuple({"id": f"callista-{category}-{code}", "brand": "Callista", "name": name,
                  "code": code, "shade": shade, "color": color, "category": category,
                  "finish": finish, "description": description, "image": image,
                  "source": SOURCE, "source_page": page} for code, shade, color in shades)

PRODUCTS += _shades("foundation", "Total Perfecting Foundation", FOUNDATION_SHADES, "مات",
                    "کرم‌پودر با پوشش قابل افزایش؛ ۳۰ میلی‌لیتر", "face_makeup/images/callista-foundation.png", 17)
PRODUCTS += _shades("concealer", "Cover-Up Concealer", CONCEALER_SHADES, "پوشش متوسط تا بالا",
                    "کانسیلر با اپلیکاتور پهن؛ ۴ میلی‌لیتر", "face_makeup/images/callista-concealer.png", 20)
# Product lines confirmed on the manufacturers' sites. Shade colours have not
# been measured, so these entries do not offer virtual try-on.
REFERENCE_PRODUCTS = (
    ("Maybelline", "Fit Me Matte + Poreless Foundation", "foundation", "https://www.maybelline.com/face-makeup/foundation-makeup/fit-me-matte-poreless-foundation"),
    ("Maybelline", "Fit Me Concealer", "concealer", "https://www.maybelline.com/face-makeup/concealer/fit-me-concealer"),
    ("NYX", "Bare With Me Concealer Serum", "concealer", "https://www.nyxcosmetics.com/face/concealer/bare-with-me-concealer-serum/NYX_971.html"),
    ("NYX", "Butter Gloss", "lipstick", "https://www.nyxcosmetics.com/lip/lip-gloss/butter-gloss-non-sticky-lip-gloss/NYX_089.html"),
    ("MAC", "Studio Fix Tech Cream-To-Powder Foundation", "foundation", "https://www.maccosmetics.com/pages/explore-mac-studio-foundations"),
    ("MAC", "Studio Fix 36HR Smooth Angles Concealer", "concealer", "https://www.maccosmetics.com/pages/explore-mac-studio-foundations"),
)
PRODUCTS += tuple({"id": "reference-" + str(i), "brand": brand, "name": name,
                   "category": category, "source": source, "color": None}
                  for i, (brand, name, category, source) in enumerate(REFERENCE_PRODUCTS))
# Approximate illustrative colours, not manufacturer-calibrated swatches.
# Keep each shade attached to the exact product line.
SHADE_SETS = (
    ("NYX", "Butter Gloss", "lipstick", "https://www.nyxcosmetics.com/lip/lip-gloss/butter-gloss-non-sticky-lip-gloss/NYX_089.html", (
        ("BLG05", "Crème Brulee", "#BF8582"), ("BLG07", "Tiramisu", "#AE7371"),
        ("BLG14", "Madeleine", "#B28478"), ("BLG15", "Angel Food Cake", "#B2767C"),
        ("BLG16", "Praline", "#9F6D63"))),
    ("MAC", "Matte Lipstick", "lipstick", "https://www.maccosmetics.com/products/13854/products/makeup/lips/lipstick", (
        ("Ruby Woo", "Ruby Woo", "#A51F2F"), ("Velvet Teddy", "Velvet Teddy", "#A57469"),
        ("Chili", "Chili", "#A84432"), ("Mehr", "Mehr", "#A76B70"), ("Diva", "Diva", "#6F2634"))),
    ("Maybelline", "Fit Me Matte + Poreless Foundation", "foundation", "https://www.maybelline.com/face-makeup/foundation-makeup/fit-me-matte-poreless-foundation", (
        ("110", "Porcelain", "#E8C6AD"), ("112", "Natural Ivory", "#E4BFA5"),
        ("120", "Classic Ivory", "#DEB79B"), ("125", "Nude Beige", "#D7AD90"),
        ("128", "Warm Nude", "#D7AA87"), ("220", "Natural Beige", "#C79575"),
        ("310", "Sun Beige", "#B68160"), ("330", "Toffee", "#9D6A4F"))),
    ("Maybelline", "Fit Me Concealer", "concealer", "https://www.maybelline.com/face-makeup/concealer/fit-me-concealer", (
        ("05", "Ivory", "#E8C8B2"), ("10", "Light", "#E5C1A7"),
        ("15", "Fair", "#EACBB7"), ("20", "Sand", "#D9B090"),
        ("25", "Medium", "#C89674"), ("30", "Honey", "#B98160"))),
)
PRODUCTS += tuple({"id": brand.lower() + "-" + category + "-" + code.lower().replace(" ", "-"),
                   "brand": brand, "name": name, "code": code, "shade": shade,
                   "color": color, "category": category, "finish": "رنگ تقریبی",
                   "description": "رنگ نمایشی تقریبی؛ قبل از خرید با نمونه واقعی مقایسه شود.",
                   "source": source}
                  for brand, name, category, source, shades in SHADE_SETS
                  for code, shade, color in shades)
BRANDS = tuple(sorted({p["brand"] for p in PRODUCTS}))
