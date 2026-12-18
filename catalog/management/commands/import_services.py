# import_services.py — Django management command
# Place at: <app>/management/commands/import_services.py
#
# Usage:
#   python manage.py import_services catalog\data\services.json --dry-run
#   python manage.py import_services catalog\data\services.json --demo

import json
from datetime import date

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils.dateparse import parse_date

from catalog.models import BeautySalon, Hall, Service


def _strict_object(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError(f"کلید تکراری در JSON: «{key}»")
        obj[key] = value
    return obj


SERVICE_TYPE_MAP = {
    **dict((value, value) for value, label in Service.ServiceType.choices),
    "عکاسی و فیلم‌برداری": Service.ServiceType.PHOTOGRAPHER,
    "مزون لباس عروس": Service.ServiceType.DRESS,
    "گل‌آرایی و ماشین عروس": Service.ServiceType.DECORATION,
    "موسیقی": Service.ServiceType.MUSIC,
    "ماشین عروس": Service.ServiceType.TRANSPORT,
    "کیک و شیرینی": Service.ServiceType.CAKE,
    "کارت دعوت": Service.ServiceType.INVITATION,
    "پذیرایی": Service.ServiceType.CATERING,
    "تالار": Service.ServiceType.HALL,
    "آرایشگاه‌ها": Service.ServiceType.BEAUTY_SALON,
    "آرایشگاه": Service.ServiceType.BEAUTY_SALON,
    "hall": Service.ServiceType.HALL,
    "beauty_salon": Service.ServiceType.BEAUTY_SALON,
}

COMMON_MAP = {
    "name": "name",
    "city": "city",
    "address": "address",
    "phone": "phone",
    "description": "description",
    "base_price": "base_price",
    "price_per_guest": "price_per_guest",
    "style": "style",
    "website": "website_url",
    "instagram": "instagram_url",
    "last_price_update": "last_price_checked_at",
    "is_active": "is_active",
    "pricing_mode": "pricing_mode",
    "tier": "tier",
}

HALL_MAP = {
    "min_capacity": "min_capacity",
    "max_capacity": "max_capacity",
    "has_parking": "has_parking",
    "event_license": "event_license",
    "has_outdoor_space": "has_open_space",
}

SALON_MAP = {
    "min_capacity": "min_capacity",
    "max_capacity": "max_capacity",
    "has_parking": "has_parking",
    "event_license": "event_license",
    "has_outdoor_space": "has_open_space",
}

KNOWN_KEYS = set(COMMON_MAP) | {"id", "service_type"} | set(HALL_MAP)


class Command(BaseCommand):
    help = "ورود و به‌روزرسانی تمام دسته‌های خدمات؛ --demo برای داده نمایشی."

    def add_arguments(self, parser):
        parser.add_argument("path", nargs="?", default="catalog/data/services.json")
        parser.add_argument("--dry-run", action="store_true")
        parser.add_argument("--demo", action="store_true")

    def _fail(self, record_id, message):
        raise CommandError(f"رکورد id={record_id}: {message}")

    def _build_instance(self, rec):
        record_id = rec.get("id")
        if not isinstance(record_id, int) or isinstance(record_id, bool) or record_id <= 0:
            raise CommandError(
                f"رکورد بدون شناسه معتبر: «id» باید عدد صحیح مثبت باشد (دریافتی: {record_id!r})."
            )

        unknown = set(rec) - KNOWN_KEYS
        if unknown:
            self._fail(record_id, f"کلیدهای ناشناخته: {sorted(unknown)}")

        stype_raw = rec.get("service_type")
        if stype_raw not in SERVICE_TYPE_MAP:
            self._fail(record_id, f"service_type ناشناخته: {stype_raw!r}")
        stype = SERVICE_TYPE_MAP[stype_raw]

        model = {Service.ServiceType.HALL: Hall, Service.ServiceType.BEAUTY_SALON: BeautySalon}.get(stype, Service)

        try:
            instance = model(service_type=stype)
            for src, dst in COMMON_MAP.items():
                if src in rec and rec[src] is not None:
                    value = rec[src]
                    if dst == "last_price_checked_at":
                        value = parse_date(value) if isinstance(value, str) else None
                        if value is None:
                            self._fail(record_id, "تاریخ قیمت باید به شکل YYYY-MM-DD باشد.")
                    setattr(instance, dst, value)
            fmap = HALL_MAP if stype == Service.ServiceType.HALL else SALON_MAP
            for src, dst in fmap.items():
                if src in rec and rec[src] is not None:
                    if hasattr(instance, dst):
                        setattr(instance, dst, rec[src])
            instance.dataset_id = record_id
            instance.source_data = dict(rec)

            # --- تغییر کلیدی: skip unique validation ---
            # چون خود حلقه‌ی handle() منطق upsert داره.
            instance.full_clean(validate_unique=False, validate_constraints=False)

        except ValueError as exc:
            self._fail(record_id, str(exc))
        except Exception as exc:
            msg = getattr(exc, "message_dict", None) or str(exc)
            self._fail(record_id, f"خطای اعتبارسنجی: {msg}")
        return instance

    def handle(self, *args, **options):
        path = options["path"]
        dry_run = options["dry_run"]
        demo = options["demo"]

        try:
            with open(path, "rb") as fh:
                text = fh.read().decode("utf-8-sig")
        except OSError as exc:
            raise CommandError(f"خواندن فایل ممکن نیست: {exc}")

        try:
            data = json.loads(text, object_pairs_hook=_strict_object)
        except ValueError as exc:
            raise CommandError(f"JSON نامعتبر: {exc}")

        if not isinstance(data, list):
            raise CommandError("ریشه فایل JSON باید یک لیست باشد.")
        if not data:
            raise CommandError("فایل خالی است.")

        seen_ids = set()
        instances = []
        for rec in data:
            if not isinstance(rec, dict):
                raise CommandError("هر رکورد باید یک شیء JSON باشد.")
            rid = rec.get("id")
            if not isinstance(rid, int) or isinstance(rid, bool) or rid <= 0:
                raise CommandError(f"«id» نامعتبر: {rid!r}")
            if rid in seen_ids:
                raise CommandError(f"شناسه تکراری در فایل: id={rid}")
            seen_ids.add(rid)
            instances.append(self._build_instance(rec))

        self.stdout.write(
            f"پارس شد: {len(instances)} رکورد "
            f"(تالار: {sum(1 for i in instances if isinstance(i, Hall))}, "
            f"آرایشگاه: {sum(1 for i in instances if isinstance(i, BeautySalon))})."
        )

        if demo:
            for inst in instances:
                inst.is_demo = True

        with transaction.atomic():
            created = updated = 0
            for inst in instances:
                existing = Service.objects.filter(dataset_id=inst.dataset_id).first()

                if existing is not None:
                    model = type(inst)
                    target = model.objects.filter(pk=existing.pk).first()
                    if target is None:
                        self._fail(
                            inst.dataset_id,
                            "رکورد موجود پیدا شد اما نوع زیرکلاس نمی‌خواند."
                        )
                    for f in inst._meta.concrete_fields:
                        if f.primary_key or f.attname in ("id", "created_at", "updated_at",
                                         "dataset_id", "source_data", "is_demo"):
                            continue
                        # Updating a partial import must not reset staff-maintained
                        # price modes, tiers, dates or facilities to model defaults.
                        supplied = {dst for src, dst in {**COMMON_MAP, **HALL_MAP, **SALON_MAP}.items() if src in inst.source_data and inst.source_data[src] is not None}
                        if f.attname not in supplied and f.attname != "service_type":
                            continue
                        setattr(target, f.attname, getattr(inst, f.attname))
                    if demo:
                        target.is_demo = True
                    target.source_data = inst.source_data
                    target.full_clean(validate_unique=False, validate_constraints=False)
                    target.save()
                    updated += 1
                    self.stdout.write(f"به‌روزرسانی شد: id={inst.dataset_id} {inst.name}")
                else:
                    inst.save()
                    created += 1
                    self.stdout.write(f"ایجاد شد: id={inst.dataset_id} {inst.name}")

            if dry_run:
                transaction.set_rollback(True)
                self.stdout.write(self.style.WARNING(
                    "DRY-RUN: تراکنش rollback شد؛ هیچ داده‌ای ذخیره نشد."
                ))

        self.stdout.write(self.style.SUCCESS(
            f"پایان: {created} ایجاد، {updated} به‌روزرسانی"
            + (" (DRY-RUN)" if dry_run else "") + "."
        ))
