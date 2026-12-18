import json
from datetime import timedelta
from django.conf import settings
from django.core.management.base import BaseCommand
from django.db.models import Q
from django.utils import timezone
from catalog.models import Hall, Service
from ai_chat.planner import CATEGORIES


class Command(BaseCommand):
    help = "Report catalog coverage and missing pricing/contact/capacity data without changing records."

    def add_arguments(self, parser):
        parser.add_argument("--json", action="store_true")

    def handle(self, *args, **options):
        active = Service.objects.filter(is_active=True)
        cutoff = (timezone.localdate() if settings.USE_TZ else timezone.now().date()) - timedelta(days=180)
        report = {"active": active.count(), "demo": active.filter(is_demo=True).count(),
                  "real": active.filter(is_demo=False).count(),
                  "missing_contact": active.filter(Q(phone="") | Q(address="")).count(),
                  "stale_or_undated": active.filter(Q(last_price_checked_at__isnull=True) | Q(last_price_checked_at__lt=cutoff)).count(),
                  "unknown_hall_capacity": Hall.objects.filter(is_active=True, max_capacity__isnull=True).count(), "cities": {}}
        for city in sorted(set(active.values_list("city", flat=True))):
            query = active.filter(city=city)
            report["cities"][city] = {category: {"active": query.filter(service_type=service_type).count(), "real": query.filter(service_type=service_type, is_demo=False).count()} for category, service_type in CATEGORIES.items()}
        self.stdout.write(json.dumps(report, ensure_ascii=options["json"], indent=2))
