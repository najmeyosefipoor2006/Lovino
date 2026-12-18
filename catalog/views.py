from django.core.paginator import Paginator
from django.db.models import Q
from django.conf import settings
from django.shortcuts import get_object_or_404, render

from .forms import WeddingNeedsForm
from .models import BeautySalon, Hall, Service
from .pricing import estimate_service_cost


def service_list(request):
    services = Service.objects.filter(is_active=True).select_related("hall", "beautysalon")
    if not settings.WEDDING_ALLOW_DEMO:
        services = services.filter(is_demo=False)

    cities = (
        services
        .exclude(city="")
        .exclude(city__isnull=True)
        .order_by("city")
        .values_list("city", flat=True)
        .distinct()
    )

    city = request.GET.get("city", "").strip()
    service_type = request.GET.get("type", "").strip()
    max_price = request.GET.get("max_price", "").strip()
    search = request.GET.get("q", "").strip()[:100]
    guest_input = request.GET.get("guests", "").strip()
    guest_count = None

    error = ""

    if search:
        services = services.filter(Q(name__icontains=search) | Q(city__icontains=search) | Q(address__icontains=search) | Q(description__icontains=search))
    if guest_input:
        try:
            guest_count = int(guest_input.translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")))
            if not 1 <= guest_count <= 100000:
                raise ValueError
        except ValueError:
            guest_count = None
            error = "تعداد مهمان باید بین ۱ و ۱۰۰٬۰۰۰ باشد."

    if city:
        services = services.filter(city=city)

    if service_type == "hall":
        services = services.filter(
            pk__in=Hall.objects.values_list("pk", flat=True)
        )
    elif service_type == "salon":
        services = services.filter(
            pk__in=BeautySalon.objects.values_list("pk", flat=True)
        )
    elif service_type in Service.ServiceType.values:
        services = services.filter(service_type=service_type)

    if max_price:
        try:
            price = int(max_price)
            if price < 0 or price > 10**15:
                raise ValueError
        except ValueError:
            error = "سقف قیمت باید عددی صحیح بین صفر و ۱۰۰۰۰۰۰۰۰۰۰۰۰۰۰۰ باشد."
        else:
            services = services.filter(base_price__lte=price)

    services = services.order_by("name", "pk")

    paginator = Paginator(services, 12)
    page_obj = paginator.get_page(request.GET.get("page"))
    for service in page_obj.object_list:
        service.estimated_cost = estimate_service_cost(service, guest_count) if guest_count else None
        service.base_price_display = f"{service.base_price:,}" if service.base_price is not None else None
        service.per_guest_display = f"{service.price_per_guest:,}" if service.price_per_guest is not None else None
        service.estimated_cost_display = f"{service.estimated_cost:,}" if service.estimated_cost is not None else None

    query_params = request.GET.copy()
    query_params.pop("page", None)
    filter_query = query_params.urlencode()

    context = {
        "page_obj": page_obj,
        "cities": cities,
        "selected_city": city,
        "selected_type": service_type,
        "max_price": max_price,
        "error": error,
        "filter_query": filter_query,
        "service_types": Service.ServiceType.choices,
        "search": search,
        "guest_input": guest_input,
        "guest_count": guest_count,
    }

    return render(request, "catalog/service_list.html", context)


def service_detail(request, pk):
    visible = Service.objects.filter(is_active=True)
    if not settings.WEDDING_ALLOW_DEMO:
        visible = visible.filter(is_demo=False)
    service = get_object_or_404(visible, pk=pk)

    hall = Hall.objects.filter(pk=service.pk).first()
    salon = BeautySalon.objects.filter(pk=service.pk).first()

    context = {
        "service": service,
        "hall": hall,
        "salon": salon,
    }

    return render(request, "catalog/service_detail.html", context)


def wedding_planner(request):
    submitted = bool(request.GET)
    form = WeddingNeedsForm(request.GET if submitted else None)

    recommendations = []
    searched = False

    if submitted and form.is_valid():
        searched = True

        city = form.cleaned_data["city"]
        guest_count = form.cleaned_data["guest_count"]
        total_budget = form.cleaned_data["total_budget"]

        halls = Hall.objects.filter(
            is_active=True,
            city=city,
            min_capacity__lte=guest_count,
            max_capacity__gte=guest_count,
            price_per_guest__gt=0,
        )
        salons = BeautySalon.objects.filter(
            is_active=True,
            city=city,
            base_price__gt=0,
        )

        if form.cleaned_data["require_parking"]:
            halls = halls.filter(has_parking=True)

        if form.cleaned_data["require_open_space"]:
            halls = halls.filter(has_open_space=True)

        # ترکیب هر تالار با هر آرایشگاه
        for hall in halls:
            hall_cost = estimate_service_cost(hall, guest_count)
            for salon in salons:
                salon_cost = salon.base_price
                estimated_cost = hall_cost + salon_cost

                if estimated_cost <= total_budget:
                    recommendations.append({
                        "hall": hall,
                        "salon": salon,
                        "hall_cost": hall_cost,
                        "salon_cost": salon_cost,
                        "estimated_cost": estimated_cost,
                        "remaining_budget": total_budget - estimated_cost,
                    })

        recommendations.sort(
            key=lambda item: (
                item["estimated_cost"],
                item["hall"].pk,
                item["salon"].pk,
            )
        )

    return render(
        request,
        "catalog/wedding_planner.html",
        {
            "form": form,
            "searched": searched,
            "recommendations": recommendations,
        },
    )
