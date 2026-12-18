"""Fill demo gaps without pretending to have verified vendors or market prices."""
import hashlib
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from catalog.models import Service

DEMO = [
    ("music", "موسیقی", 12_000_000, 18_000_000),
    ("transport", "ماشین مراسم", 8_000_000, 12_000_000),
    ("cake", "کیک مراسم", 4_000_000, 6_000_000),
    ("invitation", "دعوت‌نامه", 1_000_000, 2_000_000),
]


class Command(BaseCommand):
    help = "Create explicitly synthetic examples for the four missing wedding categories."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true")

    def handle(self, *args, **options):
        cities = sorted(set(Service.objects.filter(is_demo=True).exclude(city="").values_list("city", flat=True)))
        if not cities:
            raise CommandError("Import the bundled demo catalog first with import_services --demo.")
        created = 0
        with transaction.atomic():
            for city in cities:
                for category, label, economy, standard in DEMO:
                    for tier, amount in [("economy", economy), ("standard", standard)]:
                        seed = f"wedding-demo-v1:{city}:{category}:{tier}"
                        dataset_id = 1_000_000_000 + int(hashlib.sha256(seed.encode()).hexdigest()[:8], 16) % 800_000_000
                        existing = Service.objects.filter(dataset_id=dataset_id).first()
                        if existing:
                            if existing.source_data.get("demo_seed") != seed:
                                raise CommandError("Dataset identifier collision; no data were changed.")
                            continue
                        Service.objects.create(dataset_id=dataset_id, name=f"نمونه آزمایشی {label} {'اقتصادی' if tier == 'economy' else 'استاندارد'} — {city}", service_type=category, city=city, base_price=amount, pricing_mode="fixed", tier=tier, is_demo=True, description="خدمت و مبلغ کاملاً فرضی برای آزمایش نرم‌افزار؛ ارائه‌دهنده واقعی نیست. نشانی و شماره تماس عمداً ثبت نشده‌اند.", source_data={"demo_seed": seed, "synthetic": True})
                        created += 1
            if options["dry_run"]:
                transaction.set_rollback(True)
        self.stdout.write(self.style.SUCCESS(f"Synthetic examples: {created}; cities: {len(cities)}" + (" (dry-run; rolled back)" if options["dry_run"] else "")))
