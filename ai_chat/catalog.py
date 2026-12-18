from catalog.models import Hall, BeautySalon
from catalog.pricing import estimate_service_cost


def _extract_style_words(style):
    """نرمال‌سازی سادهٔ سبک و جداسازی کلمات کلیدی."""
    if not style:
        return []

    text = (
        str(style)
        .replace("٬", ",")
        .replace("،", ",")
        .replace("/", ",")
        .replace(" و ", ",")
    )

    return [
        word.strip().replace("\u200c", "").replace("\u200f", "")
        for word in text.split(",")
        if word.strip()
    ]


def _serialize_hall(hall, guest_count):
    estimated_cost = None

    if hall.price_per_guest is not None:
        estimated_cost = estimate_service_cost(hall, guest_count)

    return {
        "type": "hall",
        "id": hall.pk,
        "name": hall.name,
        "city": hall.city,
        "address": hall.address,
        "description": hall.description,
        "style": hall.style,
        "price_per_guest": hall.price_per_guest,
        "estimated_cost": estimated_cost,
        "min_capacity": hall.min_capacity,
        "max_capacity": hall.max_capacity,
        "has_parking": hall.has_parking,
        "has_open_space": hall.has_open_space,
        "has_ceremony_hall": hall.has_ceremony_hall,
        "phone": hall.phone,
        "website_url": hall.website_url,
        "instagram_url": hall.instagram_url,
    }


def find_halls(
    city=None,
    guest_count=None,
    hall_budget=None,
    require_parking=False,
    require_open_space=False,
    style=None,
    limit=5,
):
    queryset = Hall.objects.filter(
        is_active=True,
        price_per_guest__gt=0,
    )

    if city:
        queryset = queryset.filter(city__iexact=city)

    if guest_count:
        queryset = queryset.filter(
            min_capacity__lte=guest_count,
            max_capacity__gte=guest_count,
        )

    if require_parking:
        queryset = queryset.filter(has_parking=True)

    if require_open_space:
        queryset = queryset.filter(has_open_space=True)

    if hall_budget is not None and guest_count:
        max_price_per_guest = int(hall_budget) // int(guest_count)
        if max_price_per_guest > 0:
            queryset = queryset.filter(
                price_per_guest__lte=max_price_per_guest
            )

    results = [
        _serialize_hall(hall, guest_count or 0)
        for hall in queryset
    ]

    if hall_budget is not None and guest_count:
        results = [
            item
            for item in results
            if item["estimated_cost"] is not None
            and item["estimated_cost"] <= hall_budget
        ]

    # فیلتر سبک: تطبیق سادهٔ نرمال‌شده با fallback
    style_words = _extract_style_words(style)

    if style_words:
        matched = [
            item
            for item in results
            if item["style"]
            and any(
                word in _extract_style_words(item["style"])
                for word in style_words
            )
        ]
        # اصل «نبودن اطلاعات ≠ پاسخ منفی»:
        # اگر سبک پیدا نشد، به‌جای خالی، همهٔ نتایج را برمی‌گردانیم.
        if matched:
            results = matched

    if guest_count:
        results.sort(
            key=lambda item: (
                item["estimated_cost"] is None,
                item["estimated_cost"] or 0,
                item["id"] or 0,
            )
        )
    else:
        results.sort(
            key=lambda item: (
                item["price_per_guest"] is None,
                item["price_per_guest"] or 0,
                item["id"] or 0,
            )
        )

    return results[:limit]


def find_beauty_salons(
    city=None,
    limit=5,
):
    queryset = BeautySalon.objects.filter(
        is_active=True,
    )

    if city:
        queryset = queryset.filter(city__iexact=city)

    results = []

    for salon in queryset.order_by("base_price", "id")[:limit]:
        results.append(
            {
                "type": "beauty_salon",
                "id": salon.pk,
                "name": salon.name,
                "city": salon.city,
                "address": salon.address,
                "description": salon.description,
                "base_price": salon.base_price,
                "gender": salon.gender,
                "min_capacity": salon.min_capacity,
                "max_capacity": salon.max_capacity,
                "has_bridal_room": salon.has_bridal_room,
                "offers_makeup": salon.offers_makeup,
                "offers_hair_styling": salon.offers_hair_styling,
                "has_parking": salon.has_parking,
                "phone": salon.phone,
                "website_url": salon.website_url,
                "instagram_url": salon.instagram_url,
            }
        )

    return results
