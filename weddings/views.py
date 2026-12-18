import json
import uuid
from datetime import timedelta
import jdatetime
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Max
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, render
from django.utils import timezone
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_POST, require_http_methods
from ai_chat.budget import FA_LABELS
from ai_chat.models import Conversation, Message
from ai_chat.planner import CATEGORIES, build_package, format_package
from ai_chat.views import _error, _is_processing, _json_body, owner_key
from memory.models import AssistantMemory
from .checklist import TASKS
from .forms import CeremonyDateField, EconomyForm, ExpenseForm, GuestForm, ProfileForm, TaskForm
from .models import EconomyPlan, PlanningTask, SavedPackage, WeddingExpense, WeddingGuest

RECORDS = {"tasks": (PlanningTask, TaskForm, 500), "guests": (WeddingGuest, GuestForm, 2000), "expenses": (WeddingExpense, ExpenseForm, 1000)}


def _serialize(record):
    if isinstance(record, SavedPackage):
        return {"id": str(record.pk), "title": record.title, "snapshot": record.snapshot, "version": record.version, "parent_id": str(record.parent_id) if record.parent_id else None, "preferred": record.preferred, "created_at": record.created_at.isoformat()}
    form = RECORDS[{PlanningTask: "tasks", WeddingGuest: "guests", WeddingExpense: "expenses"}[type(record)]][1]
    data = {field: getattr(record, field) for field in form.Meta.fields if field != "due_date"}
    data.update(id=str(record.pk), updated_at=record.updated_at.isoformat())
    if hasattr(record, "due_date"):
        value = record.due_date
        data.update(due_date=value.isoformat() if value else "", due_date_fa=jdatetime.date.fromgregorian(date=value).strftime("%Y/%m/%d") if value else "")
    return data


def _profile(key):
    memory = AssistantMemory.objects.filter(owner_key=key).first()
    return memory.facts if memory else {}


def _state(key):
    facts = _profile(key)
    tasks = list(PlanningTask.objects.filter(owner_key=key))
    guests = list(WeddingGuest.objects.filter(owner_key=key))
    expenses = list(WeddingExpense.objects.filter(owner_key=key))
    amount, paid = sum(row.amount for row in expenses), sum(row.paid for row in expenses)
    budget, today = facts.get("budget") or 0, (timezone.localdate() if settings.USE_TZ else timezone.now().date())
    expected = sum(row.party_size for row in guests if row.rsvp != "no")
    try:
        ceremony_date = CeremonyDateField(required=False).clean(facts.get("wedding_date"))
    except ValidationError:
        ceremony_date = None
    return {
        "profile": facts, "categories": FA_LABELS,
        "tasks": [_serialize(row) for row in tasks], "guests": [_serialize(row) for row in guests],
        "expenses": [_serialize(row) for row in expenses],
        "packages": [_serialize(row) for row in SavedPackage.objects.filter(owner_key=key)],
        "stats": {"tasks_done": sum(row.status == "done" for row in tasks), "tasks_total": len(tasks),
                  "tasks_overdue": sum(bool(row.due_date and row.due_date < today and row.status != "done") for row in tasks),
                  "guests_confirmed": sum(row.party_size for row in guests if row.rsvp == "yes"), "guests_expected": expected,
                  "guests_pending": sum(row.party_size for row in guests if row.rsvp == "pending"),
                  "guest_difference": expected - (facts.get("guest_count") or 0),
                  "expense_total": amount, "paid": paid, "unpaid": amount - paid,
                  "budget_remaining": budget - amount if budget else None,
                  "payments_overdue": sum(row.amount - row.paid for row in expenses if row.due_date and row.due_date < today)},
        "today": today.isoformat(), "days_until_ceremony": (ceremony_date - today).days if ceremony_date else None,
    }


@ensure_csrf_cookie
@require_GET
def dashboard(request):
    owner_key(request)
    return render(request, "weddings/dashboard.html")


@require_GET
def state(request):
    return JsonResponse(_state(owner_key(request)))


@require_http_methods(["PATCH"])
def profile(request):
    key, data = owner_key(request), _json_body(request)
    if data is None or not data or set(data) - set(ProfileForm.base_fields):
        return _error("اطلاعات فرم معتبر نیست.")
    for field in ("require_parking", "require_open_space"):
        if field in data and type(data[field]) is not bool:
            return _error("گزینه امکانات باید درست یا نادرست باشد.")
    form = ProfileForm(data)
    if not form.is_valid():
        return _error("؛ ".join(str(error) for errors in form.errors.values() for error in errors))
    with transaction.atomic():
        conversations = list(Conversation.objects.filter(owner_key=key).select_for_update())
        if any(_is_processing(row) for row in conversations):
            return _error("تا پایان پاسخ مشاور صبر کن؛ بعد اطلاعات مراسم رو ویرایش کن.", 409)
        memory, _ = AssistantMemory.objects.get_or_create(owner_key=key)
        facts = dict(memory.facts)
        for field in data:
            value = form.cleaned_data[field]
            if field == "wedding_date" and value:
                value = jdatetime.date.fromgregorian(date=value).strftime("%Y/%m/%d")
            if field == "notes":
                value = [line.strip()[:500] for line in value.splitlines() if line.strip()][-20:]
            if value in (None, "", []):
                facts.pop(field, None)
            else:
                facts[field] = value
        memory.facts = facts
        memory.save()
        for conversation in conversations:
            current = dict(conversation.facts)
            for field in data:
                current.pop(field, None)
                if field in facts:
                    current[field] = facts[field]
            conversation.facts, conversation.pending_field = current, ""
            conversation.save(update_fields=["facts", "pending_field", "updated_at"])
    return JsonResponse({"profile": facts})


@require_http_methods(["POST", "PATCH", "DELETE"])
def records(request, kind, record_id=None):
    if kind not in RECORDS:
        return _error("بخش پیدا نشد.", 404)
    key, (model, form_class, limit) = owner_key(request), RECORDS[kind]
    record = get_object_or_404(model, owner_key=key, pk=record_id) if record_id else None
    if request.method == "DELETE":
        if not record:
            return _error("شناسه لازم است.")
        record.delete()
        return JsonResponse({"deleted": True})
    if (request.method == "PATCH") != bool(record):
        return _error("روش درخواست معتبر نیست.")
    data = _json_body(request)
    if data is None or set(data) - set(form_class.Meta.fields):
        return _error("اطلاعات فرم معتبر نیست.")
    if record:
        values = {field: getattr(record, field) for field in form_class.Meta.fields}
        values.update(data)
    else:
        if model.objects.filter(owner_key=key).count() >= limit:
            return _error("به سقف رکوردهای این بخش رسیدی؛ موارد قبلی رو مدیریت کن.", 409)
        values = data
    form = form_class(values, instance=record)
    if not form.is_valid():
        return _error("؛ ".join(str(error) for errors in form.errors.values() for error in errors))
    row = form.save(commit=False)
    row.owner_key = key
    row.save()
    return JsonResponse({"record": _serialize(row)}, status=200 if record else 201)


@require_POST
def generate_checklist(request):
    key = owner_key(request)
    if PlanningTask.objects.filter(owner_key=key).count() > 480:
        return _error("برای اضافه‌شدن چک‌لیست باید تعداد کارها کمتر از ۴۸۰ باشد.", 409)
    try:
        wedding_date = CeremonyDateField(required=False).clean(_profile(key).get("wedding_date"))
    except ValidationError:
        wedding_date = None
    created = 0
    with transaction.atomic():
        for code, title, category, offset in TASKS:
            _, new = PlanningTask.objects.get_or_create(owner_key=key, template_key=code, defaults={"title": title, "category": category, "due_date": wedding_date + timedelta(days=offset) if wedding_date else None})
            created += int(new)
    return JsonResponse({"created": created, "tasks": [_serialize(row) for row in PlanningTask.objects.filter(owner_key=key)]})


@require_POST
def save_package(request):
    key, data = owner_key(request), _json_body(request)
    try:
        message_id = uuid.UUID(data["message_id"])
    except (TypeError, ValueError, KeyError, AttributeError):
        return _error("شناسه پیام معتبر نیست.")
    message = get_object_or_404(Message, pk=message_id, conversation__owner_key=key, role="assistant")
    variant = data.get("variant", "main")
    if not isinstance(variant, str) or variant not in {"main", "balanced", "economy", "alternative"}:
        return _error("گزینه پکیج معتبر نیست.")
    if variant == "main":
        snapshot = message.payload.get("package")
    else:
        snapshot = next((package for package in message.payload.get("packages", []) if package.get("variant_key") == variant), None)
    if not snapshot:
        return _error("این پیام پکیج ندارد.")
    if variant == "main" and message.payload.get("packages"):
        variant = snapshot.get("variant_key", "main")
    existing = SavedPackage.objects.filter(owner_key=key, source_message=message, source_variant=variant).first()
    if existing:
        return JsonResponse({"package": _serialize(existing), "created": False})
    if SavedPackage.objects.filter(owner_key=key).count() >= 100:
        return _error("حداکثر ۱۰۰ نسخه پکیج می‌تونی ذخیره کنی.", 409)
    row, created = SavedPackage.objects.get_or_create(owner_key=key, source_message=message, source_variant=variant, defaults={"snapshot": snapshot, "title": snapshot["title"]})
    return JsonResponse({"package": _serialize(row), "created": created}, status=201 if created else 200)


@require_http_methods(["PATCH", "DELETE", "POST"])
def package_detail(request, package_id):
    key = owner_key(request)
    row = get_object_or_404(SavedPackage, pk=package_id, owner_key=key)
    if request.method == "DELETE":
        row.delete()
        return JsonResponse({"deleted": True})
    data = _json_body(request)
    if data is None:
        return _error("درخواست معتبر نیست.")
    if request.method == "PATCH":
        if not data or set(data) - {"title", "preferred"}:
            return _error("فقط عنوان و انتخاب پکیج قابل ویرایش است.")
        if "title" in data and (not isinstance(data["title"], str) or not 1 <= len(data["title"].strip()) <= 150):
            return _error("عنوان باید بین ۱ و ۱۵۰ حرف باشد.")
        if "preferred" in data and type(data["preferred"]) is not bool:
            return _error("انتخاب پکیج معتبر نیست.")
        with transaction.atomic():
            if data.get("preferred"):
                SavedPackage.objects.filter(owner_key=key).update(preferred=False)
            for field, value in data.items():
                setattr(row, field, value.strip() if field == "title" else value)
            row.save()
        return JsonResponse({"package": _serialize(row)})
    action = data.get("action")
    if action == "expenses":
        selected = [item for item in row.snapshot["rows"] if item.get("service")]
        if WeddingExpense.objects.filter(owner_key=key).count() + len(selected) > 1000:
            return _error("سقف هزینه‌های ثبت‌شده رعایت نشده.", 409)
        created = 0
        with transaction.atomic():
            for item in selected:
                service = item["service"]
                _, new = WeddingExpense.objects.get_or_create(owner_key=key, source_package=row, category=item["key"], defaults={"title": item["label"], "amount": service["cost"], "vendor": service["name"], "note": "برآورد پکیج ذخیره‌شده؛ مبلغ قرارداد واقعی را جایگزین کنید."})
                created += int(new)
        return JsonResponse({"created": created})
    if action != "refresh" or type(data.get("use_current_profile", False)) is not bool:
        return _error("عملیات معتبر نیست.")
    if SavedPackage.objects.filter(owner_key=key).count() >= 100:
        return _error("حداکثر ۱۰۰ نسخه پکیج می‌تونی ذخیره کنی.", 409)
    facts = dict(_profile(key) if data.get("use_current_profile") else row.snapshot["facts"])
    if not all(facts.get(field) for field in ("budget", "city", "guest_count")):
        return _error("اول بودجه، شهر و تعداد مهمان رو در اطلاعات مراسم کامل کن.")
    category = data.get("replace_category")
    if category is not None:
        if not isinstance(category, str) or category not in CATEGORIES:
            return _error("دسته خدمت معتبر نیست.")
        facts["pinned_services"] = {item["key"]: item["service"]["id"] for item in row.snapshot["rows"] if item["key"] != category and item.get("service")}
        old = next((item["service"]["id"] for item in row.snapshot["rows"] if item["key"] == category and item.get("service")), None)
        facts["excluded_service_ids"] = list(dict.fromkeys(facts.get("excluded_service_ids", []) + ([old] if old else [])))
    snapshot = build_package(facts)
    with transaction.atomic():
        parent = SavedPackage.objects.select_for_update().get(pk=row.pk)
        last = parent.versions.aggregate(last=Max("version"))["last"] or parent.version
        new = SavedPackage.objects.create(owner_key=key, title=row.title, parent=parent, version=last + 1, snapshot=snapshot)
    return JsonResponse({"package": _serialize(new)}, status=201)


@require_GET
def package_export(request, package_id):
    row = get_object_or_404(SavedPackage, pk=package_id, owner_key=owner_key(request))
    response = HttpResponse("\ufeff" + format_package(row.snapshot), content_type="text/plain; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="wedding-package.txt"'
    return response


@require_GET
def export_data(request):
    data = _state(owner_key(request))
    data["exported_at"] = timezone.now().isoformat()
    response = HttpResponse(json.dumps(data, ensure_ascii=False, indent=2), content_type="application/json; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="wedding-planner-backup.json"'
    return response


@ensure_csrf_cookie
@require_GET
def economy(request):
    owner_key(request)
    return render(request, "weddings/economy.html")


@require_http_methods(["GET", "POST"])
def economy_plan(request):
    key = owner_key(request)
    plan = EconomyPlan.objects.filter(owner_key=key).first()
    if request.method == "GET":
        return JsonResponse({"profile": _profile(key), "preferences": plan.preferences if plan else {}, "result": plan.result if plan else {}, "categories": {key: value for key, value in FA_LABELS.items() if key in CATEGORIES}})
    data = _json_body(request)
    if not data:
        return _error("اطلاعات برنامه اقتصادی معتبر نیست.")
    if data.get("action") == "save":
        if not plan or not plan.result.get("economic"):
            return _error("اول برنامه اقتصادی را محاسبه کن.")
        with transaction.atomic():
            plan = EconomyPlan.objects.select_for_update().get(pk=plan.pk)
            if not plan.saved_package_id:
                if SavedPackage.objects.filter(owner_key=key).count() >= 100:
                    return _error("به سقف پکیج‌های ذخیره‌شده رسیده‌ای.", 409)
                package = SavedPackage.objects.create(owner_key=key, title="پکیج عروسی اقتصادی", snapshot=plan.result["economic"])
                plan.saved_package = package
                plan.save(update_fields=["saved_package"])
        return JsonResponse({"package_id": str(plan.saved_package_id)})
    if set(data) - set(EconomyForm.base_fields):
        return _error("فیلد برنامه اقتصادی معتبر نیست.")
    form = EconomyForm(data)
    if not form.is_valid():
        return _error("؛ ".join(str(error) for errors in form.errors.values() for error in errors))
    values = form.cleaned_data
    facts = {**_profile(key), **{field: values[field] for field in ("budget", "guest_count", "city")}}
    from .economy import compare_economy
    result = compare_economy(facts, values.get("target_percent") or 0, values.get("fewer_guests") or 0, values["protected"], values["excluded"])
    result["economic"]["scenario"] = True
    EconomyPlan.objects.update_or_create(owner_key=key, defaults={"preferences": values, "result": result, "saved_package": None})
    return JsonResponse({"result": result, "preferences": values})
