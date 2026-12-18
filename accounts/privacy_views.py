import json
from datetime import timedelta
from django.conf import settings
from django.contrib.auth import logout
from django.core.serializers.json import DjangoJSONEncoder
from django.db import transaction
from django.http import HttpResponse, JsonResponse
from django.shortcuts import render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_POST
from ai_chat.models import Conversation, Message, MessageFeedback
from ai_chat.views import _error, _json_body, owner_key
from memory.models import AssistantMemory
from weddings.models import EconomyPlan, PlanningTask, SavedPackage, WeddingExpense, WeddingGuest
from weddings.views import _state
from .data_control import SCOPES, erase_owned_data


def _busy(key):
    return Conversation.objects.filter(owner_key=key, processing_token__isnull=False, processing_started_at__gte=timezone.now() - timedelta(seconds=settings.WEDDING_AI_TIMEOUT + 60)).exists()


@ensure_csrf_cookie
@require_GET
def privacy(request):
    owner_key(request)
    return render(request, "accounts/privacy.html", {"allow_account_deletion": settings.WEDDING_ALLOW_ACCOUNT_DELETION})


@require_GET
def summary(request):
    key = owner_key(request)
    counts = {name: model.objects.filter(owner_key=key).count() for name, model in (("conversations", Conversation), ("packages", SavedPackage), ("tasks", PlanningTask), ("guests", WeddingGuest), ("expenses", WeddingExpense), ("economy", EconomyPlan))}
    memory = AssistantMemory.objects.filter(owner_key=key).first()
    counts["memory"] = len(memory.facts) if memory else 0
    counts["messages"] = Message.objects.filter(conversation__owner_key=key).count()
    return JsonResponse({"counts": counts, "memory_fields": list(memory.facts) if memory else [], "authenticated": request.user.is_authenticated, "remote_model": settings.WEDDING_AI_PROVIDER == "compatible", "account_deletion_enabled": settings.WEDDING_ALLOW_ACCOUNT_DELETION})


@require_GET
def export_all(request):
    key = owner_key(request)
    data = {"schema_version": 1, "exported_at": timezone.now().isoformat(), "workspace": _state(key), "conversations": [], "economy": list(EconomyPlan.objects.filter(owner_key=key).values("preferences", "result", "updated_at"))}
    for row in Conversation.objects.filter(owner_key=key).prefetch_related("messages"):
        messages = []
        feedback = {str(item["message_id"]): item for item in MessageFeedback.objects.filter(message__conversation=row).values("message_id", "rating", "note")}
        for message in row.messages.all():
            messages.append({"id": str(message.pk), "role": message.role, "content": message.content, "payload": message.payload, "created_at": message.created_at, "feedback": feedback.get(str(message.pk))})
        data["conversations"].append({"id": str(row.pk), "title": row.title, "facts": row.facts, "messages": messages})
    if request.user.is_authenticated:
        data["account"] = {"username": request.user.get_username(), "email": request.user.email, "first_name": request.user.first_name, "last_name": request.user.last_name}
        from django.forms.models import model_to_dict
        from accounts.models import UserProfile
        from weddings.models import WeddingProfile
        from catalog.models import WeddingPlan
        data["legacy"] = {}
        for name, model in (("profile", UserProfile), ("wedding", WeddingProfile), ("plans", WeddingPlan)):
            data["legacy"][name] = [model_to_dict(item) for item in model.objects.filter(user=request.user)]
    response = HttpResponse(json.dumps(data, ensure_ascii=False, indent=2, cls=DjangoJSONEncoder), content_type="application/json; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="hamrah-personal-data.json"'
    response["Cache-Control"] = "no-store"
    return response


@require_POST
def erase(request):
    key, data = owner_key(request), _json_body(request)
    if not data or not isinstance(data.get("scope"), str) or data["scope"] not in SCOPES or data.get("confirmation") != "حذف":
        return _error("بخش حذف را انتخاب کن و برای تأیید «حذف» بنویس.")
    if data["scope"] == "memory_field" and (not isinstance(data.get("field"), str) or data["field"] not in {"city", "budget", "guest_count", "wedding_date", "style", "notes", "require_parking", "require_open_space", "forbid_parking", "forbid_open_space", "priorities", "low_priorities", "excluded_categories", "package_brief", "category_limits", "excluded_service_ids", "selection_mode", "pinned_services"}):
        return _error("فیلد حافظه معتبر نیست.")
    with transaction.atomic():
        list(Conversation.objects.select_for_update().filter(owner_key=key))
        if _busy(key):
            return _error("تا پایان پاسخ مشاور صبر کن و بعد حذف را انجام بده.", 409)
        erase_owned_data(key, data["scope"], data.get("field"))
        if data["scope"] == "all" and request.user.is_authenticated:
            # Legacy wedding/profile records are owned by this module too.
            from weddings.models import WeddingProfile
            from catalog.models import WeddingPlan
            from accounts.models import UserProfile
            WeddingProfile.objects.filter(user=request.user).delete()
            WeddingPlan.objects.filter(user=request.user).delete()
            UserProfile.objects.filter(user=request.user).delete()
        for field in ("ai_chat_state", "ai_chat_history"):
            request.session.pop(field, None)
    return JsonResponse({"deleted": True, "scope": data["scope"]})


@require_POST
def delete_account(request):
    if not request.user.is_authenticated:
        return _error("برای حذف حساب وارد شو.", 401)
    if not settings.WEDDING_ALLOW_ACCOUNT_DELETION:
        return _error("حذف حساب مشترک از طریق مدیریت حساب سایت اصلی انجام می‌شود. اطلاعات دستیار را می‌توانی همین‌جا پاک کنی.", 409)
    data = _json_body(request)
    if not data or data.get("confirmation") != "حذف حساب" or not isinstance(data.get("password"), str):
        return _error("رمز فعلی و عبارت «حذف حساب» لازم است.")
    # Password verification, never a password change. The credentials are never logged.
    if not request.user.has_usable_password() or not request.user.check_password(data["password"]):
        return _error("رمز فعلی درست نیست. برای حساب ورود یکپارچه از مدیریت حساب سایت اصلی استفاده کن.", 403)
    key = owner_key(request)
    with transaction.atomic():
        list(Conversation.objects.select_for_update().filter(owner_key=key))
        if _busy(key):
            return _error("تا پایان پاسخ مشاور صبر کن.", 409)
        erase_owned_data(key, "all")
        request.user.delete()
    logout(request)
    return JsonResponse({"deleted": True, "redirect": reverse("ai_chat:chat")})
