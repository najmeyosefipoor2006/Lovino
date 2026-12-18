import json
import logging
import uuid
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.db.models import Max, Q
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_POST, require_http_methods

from memory.models import AssistantMemory
from .engine import process_message
from .models import Conversation, Message, MessageFeedback
from .planner import format_package

logger = logging.getLogger(__name__)


def owner_key(request):
    if request.user.is_authenticated:
        return f"user:{request.user.pk}"
    if not request.session.get("chat_guest_key"):
        request.session["chat_guest_key"] = str(uuid.uuid4())
    return "guest:" + request.session["chat_guest_key"]


def _is_processing(conversation):
    return bool(conversation.processing_token and conversation.processing_started_at and conversation.processing_started_at >= timezone.now() - timedelta(seconds=settings.WEDDING_AI_TIMEOUT + 60))


def _import_legacy_session(request):
    """Retain the history available in the previous session-only application."""
    key = owner_key(request)
    history = request.session.get("ai_chat_history", [])
    old_state = request.session.get("ai_chat_state", {})
    if not history or not isinstance(history, list) or Conversation.objects.filter(owner_key=key).exists():
        return
    facts = {}
    for field in ("city", "style", "budget", "guest_count", "require_parking", "require_open_space"):
        value = old_state.get(field) if isinstance(old_state, dict) else None
        if value is not None:
            facts[field] = value
    if type(facts.get("budget")) is not int or not 1 <= facts["budget"] <= 10**15:
        facts.pop("budget", None)
    if type(facts.get("guest_count")) is not int or not 1 <= facts["guest_count"] <= 100000:
        facts.pop("guest_count", None)
    with transaction.atomic():
        conversation = Conversation.objects.create(owner_key=key, title="گفتگوی قبلی شما", facts=facts)
        valid_messages = [item for item in history if isinstance(item, dict) and item.get("role") in {"user", "assistant"} and isinstance(item.get("content"), str)]
        Message.objects.bulk_create([Message(conversation=conversation, role=item["role"], content=item["content"], sequence=index+1) for index, item in enumerate(valid_messages)])
        memory, _ = AssistantMemory.objects.get_or_create(owner_key=key)
        memory.facts = {**facts, **memory.facts}
        memory.save()
    request.session.pop("ai_chat_history", None)
    request.session.pop("ai_chat_state", None)


def _json_body(request):
    try:
        if len(request.body) > 32768:
            raise ValueError
        value = json.loads(request.body or b"{}")
        if not isinstance(value, dict):
            raise ValueError
        return value
    except (ValueError, UnicodeDecodeError):
        return None


def _error(message, status=400):
    return JsonResponse({"error": message}, status=status)


def _conversation_data(conversation):
    return {"id": str(conversation.pk), "title": conversation.title, "facts": conversation.facts, "updated_at": conversation.updated_at.isoformat()}


def _message_data(message):
    try:
        feedback = {"rating": message.feedback.rating, "note": message.feedback.note}
    except MessageFeedback.DoesNotExist:
        feedback = None
    return {"id": str(message.pk), "role": message.role, "content": message.content, "payload": message.payload, "sequence": message.sequence, "created_at": message.created_at.isoformat(), "feedback": feedback}


@ensure_csrf_cookie
@require_GET
def chat(request):
    owner_key(request)
    _import_legacy_session(request)
    return render(request, "ai_chat/chat.html")


@require_http_methods(["GET", "POST"])
def conversations(request):
    key = owner_key(request)
    if request.method == "POST":
        body = _json_body(request)
        if body is None:
            return _error("درخواست معتبر نیست.")
        memory, _ = AssistantMemory.objects.get_or_create(owner_key=key)
        facts = dict(memory.facts)
        # A fresh conversation can reuse remembered values, but a new package
        # still needs an explicit confirmation of its service choices.
        facts.pop("package_brief", None)
        conversation = Conversation.objects.create(owner_key=key, facts=facts)
        return JsonResponse({"conversation": _conversation_data(conversation)}, status=201)
    try:
        offset = max(0, int(request.GET.get("offset", 0)))
    except ValueError:
        return _error("شماره صفحه معتبر نیست.")
    query = Conversation.objects.filter(owner_key=key)
    search = request.GET.get("q", "").strip()[:100]
    if search:
        query = query.filter(Q(title__icontains=search) | Q(messages__content__icontains=search)).distinct()
    rows = list(query[offset:offset+51])
    memory = AssistantMemory.objects.filter(owner_key=key).first()
    return JsonResponse({"conversations": [_conversation_data(row) for row in rows[:50]], "has_more": len(rows) > 50, "memory": memory.facts if memory else {}})


@require_http_methods(["GET", "PATCH", "DELETE"])
def conversation_detail(request, conversation_id):
    conversation = get_object_or_404(Conversation, pk=conversation_id, owner_key=owner_key(request))
    if request.method == "DELETE":
        if _is_processing(conversation):
            return _error("بعد از دریافت پاسخ، گفتگو رو حذف کن.", 409)
        conversation.delete()
        return JsonResponse({"deleted": True})
    if request.method == "PATCH":
        body = _json_body(request)
        title = body.get("title") if body else None
        if not isinstance(title, str) or not 1 <= len(title.strip()) <= 120:
            return _error("عنوان باید بین ۱ و ۱۲۰ نویسه باشه.")
        conversation.title = title.strip()
        conversation.save(update_fields=["title", "updated_at"])
        return JsonResponse({"conversation": _conversation_data(conversation)})
    try:
        before = int(request.GET.get("before", 2**31))
    except ValueError:
        return _error("شماره پیام معتبر نیست.")
    page = list(conversation.messages.select_related("feedback").filter(sequence__lt=before).order_by("-sequence")[:41])
    return JsonResponse({"conversation": _conversation_data(conversation), "messages": [_message_data(message) for message in reversed(page[:40])], "has_more": len(page) > 40, "processing": _is_processing(conversation)})


@require_POST
def send_message(request, conversation_id):
    key = owner_key(request)
    conversation = get_object_or_404(Conversation, pk=conversation_id, owner_key=key)
    body = _json_body(request)
    message = body.get("message") if body else None
    if not isinstance(message, str) or not 1 <= len(message.strip()) <= 4000:
        return _error("پیام باید بین ۱ و ۴۰۰۰ نویسه باشه.")
    try:
        client_id = uuid.UUID(str(body.get("client_id")))
    except (ValueError, TypeError, AttributeError):
        return _error("شناسه درخواست معتبر نیست؛ صفحه رو تازه کن.")
    token = uuid.uuid4()
    now = timezone.now()
    expired = now - timedelta(seconds=settings.WEDDING_AI_TIMEOUT + 60)
    with transaction.atomic():
        existing = conversation.messages.filter(client_id=client_id).first()
        if existing:
            answer = conversation.messages.filter(role="assistant", sequence=existing.sequence+1).first()
            if answer:
                conversation.refresh_from_db()
                return JsonResponse({"user_message": _message_data(existing), "message": _message_data(answer), "conversation": _conversation_data(conversation), "replayed": True})
            conversation.refresh_from_db()
            last_sequence = conversation.messages.aggregate(last=Max("sequence"))["last"] or 0
            if _is_processing(conversation) or last_sequence != existing.sequence:
                return _error("این پیام هنوز در حال پردازشه؛ کمی صبر کن.", 409)
        recent_count = Message.objects.filter(conversation__owner_key=key, role="user", created_at__gte=now-timedelta(minutes=1)).count()
        if recent_count >= settings.WEDDING_CHAT_RATE_LIMIT:
            return _error("تعداد پیام‌ها زیاده؛ یک دقیقه بعد دوباره تلاش کن.", 429)
        locked = Conversation.objects.filter(pk=conversation.pk).filter(Q(processing_token__isnull=True) | Q(processing_started_at__lt=expired)).update(processing_token=token, processing_started_at=now)
        if not locked:
            return _error("هنوز دارم به پیام قبلی جواب می‌دم؛ کمی صبر کن.", 409)
        conversation.refresh_from_db()
        if existing:
            user_message = existing
            sequence = existing.sequence
            message = existing.content
        else:
            last_message = conversation.messages.order_by("-sequence").first()
            if last_message and last_message.role == "user":
                Message.objects.create(conversation=conversation, role="assistant", sequence=last_message.sequence+1, content="پردازش پیام قبلی کامل نشد؛ می‌تونی دوباره مطرحش کنی.", payload={"mode": "error"})
            sequence = (conversation.messages.aggregate(last=Max("sequence"))["last"] or 0) + 1
            user_message = Message.objects.create(conversation=conversation, role="user", content=message.strip(), client_id=client_id, sequence=sequence)
    original_facts = dict(conversation.facts)
    context = conversation.messages.filter(sequence__gt=conversation.context_start_sequence, sequence__lt=sequence)
    history = [{"role": item.role, "content": item.content} for item in reversed(list(context.order_by("-sequence")[:12]))]
    latest = context.filter(role="assistant", payload__has_key="package").filter(Q(payload__package__scenario=False) | Q(payload__package__scenario__isnull=True)).order_by("-sequence").first()
    options = context.filter(role="assistant", payload__has_key="packages").filter(Q(payload__package__scenario=False) | Q(payload__package__scenario__isnull=True)).order_by("-sequence").first()
    try:
        from weddings.context import planning_context
        reply = process_message(message.strip(), original_facts, conversation.pending_field, history, latest.payload.get("package") if latest else None, planning=planning_context(owner_key(request)), latest_options=options.payload.get("packages") if options else None)
    except Exception:
        logger.exception("Wedding assistant request failed")
        from .engine import Reply
        reply = Reply("در پردازش این پیام مشکلی پیش اومد. اطلاعات قبلیت محفوظ مونده؛ دوباره تلاش کن.", original_facts, conversation.pending_field, {"mode": "error"})
    with transaction.atomic():
        if not Conversation.objects.filter(pk=conversation.pk, processing_token=token).exists():
            return _error("این درخواست منقضی شده؛ صفحه رو تازه کن.", 409)
        answer = Message.objects.create(conversation=conversation, role="assistant", content=reply.content, payload=reply.payload or {}, sequence=sequence+1)
        conversation.facts = reply.facts
        conversation.pending_field = reply.pending_field
        conversation.processing_token = None
        conversation.processing_started_at = None
        if sequence == 1:
            conversation.title = message.strip().replace("\n", " ")[:65]
        conversation.save()
        memory, _ = AssistantMemory.objects.get_or_create(owner_key=key)
        memory.facts.update({field: value for field, value in reply.facts.items() if original_facts.get(field) != value})
        memory.save()
    return JsonResponse({"user_message": _message_data(user_message), "message": _message_data(answer), "conversation": _conversation_data(conversation)})


@require_POST
def forget_memory(request):
    key = owner_key(request)
    with transaction.atomic():
        active_since = timezone.now() - timedelta(seconds=settings.WEDDING_AI_TIMEOUT + 60)
        if Conversation.objects.filter(owner_key=key, processing_token__isnull=False, processing_started_at__gte=active_since).exists():
            return _error("بعد از دریافت پاسخ، حافظه رو پاک کن.", 409)
        AssistantMemory.objects.filter(owner_key=key).update(facts={})
        for conversation in Conversation.objects.filter(owner_key=key):
            last = conversation.messages.aggregate(last=Max("sequence"))["last"] or 0
            conversation.facts = {}
            conversation.pending_field = ""
            conversation.context_start_sequence = last
            conversation.save(update_fields=["facts", "pending_field", "context_start_sequence"])
    return JsonResponse({"forgotten": True})


@require_GET
def export_conversation(request, conversation_id):
    conversation = get_object_or_404(Conversation, pk=conversation_id, owner_key=owner_key(request))
    lines = [conversation.title, ""]
    for message in conversation.messages.all():
        lines += ["شما:" if message.role == "user" else "مشاور:", message.content]
        if message.payload.get("packages"):
            lines.extend(format_package(package) for package in message.payload["packages"])
        elif message.payload.get("package"):
            lines.append(format_package(message.payload["package"]))
        lines.append("")
    response = HttpResponse("\n".join(lines), content_type="text/plain; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="wedding-chat-{conversation.pk}.txt"'
    return response


@require_POST
def clear_chat(request):
    # Compatibility route: a new thread preserves old conversations and memory.
    request.session.pop("ai_chat_state", None)
    request.session.pop("ai_chat_history", None)
    return redirect("ai_chat:chat")


@require_http_methods(["POST", "DELETE"])
def message_action(request, message_id):
    message = get_object_or_404(Message, pk=message_id, conversation__owner_key=owner_key(request))
    if request.method == "POST":
        data = _json_body(request)
        if not data or not isinstance(data.get("rating"), str) or data["rating"] not in {"helpful", "unhelpful", "clear"} or not isinstance(data.get("note", ""), str) or len(data.get("note", "")) > 1000:
            return _error("بازخورد معتبر نیست.")
        if message.role != "assistant":
            return _error("بازخورد فقط برای پاسخ مشاور است.")
        if data["rating"] == "clear":
            MessageFeedback.objects.filter(message=message).delete()
            return JsonResponse({"saved": False})
        MessageFeedback.objects.update_or_create(message=message, defaults={"rating": data["rating"], "note": data.get("note", "").strip()})
        return JsonResponse({"saved": True})
    with transaction.atomic():
        conversation = Conversation.objects.select_for_update().get(pk=message.conversation_id)
        active_since = timezone.now() - timedelta(seconds=settings.WEDDING_AI_TIMEOUT + 60)
        if Conversation.objects.filter(owner_key=conversation.owner_key, processing_token__isnull=False, processing_started_at__gte=active_since).exists():
            return _error("بعد از دریافت پاسخ، پیام را حذف کن.", 409)
        # Remove the complete user/assistant turn so no orphan response is sent to the model.
        first = message.sequence if message.role == "user" else message.sequence - 1
        pair = conversation.messages.filter(sequence__in=[first, first + 1])
        ids = [str(value) for value in pair.values_list("pk", flat=True)]
        from weddings.models import SavedPackage
        SavedPackage.objects.filter(source_message__in=pair).delete()
        pair.delete()
        # Facts can originate in deleted content. Discard this thread's derived
        # context and global facts to prevent the deleted turn from being recalled.
        conversation.facts = {}
        conversation.pending_field = ""
        conversation.context_start_sequence = conversation.messages.aggregate(last=Max("sequence"))["last"] or 0
        conversation.save()
        AssistantMemory.objects.filter(owner_key=conversation.owner_key).update(facts={})
        for other in Conversation.objects.filter(owner_key=conversation.owner_key).exclude(pk=conversation.pk):
            other.facts, other.pending_field = {}, ""
            other.context_start_sequence = other.messages.aggregate(last=Max("sequence"))["last"] or 0
            other.save(update_fields=["facts", "pending_field", "context_start_sequence"])
    return JsonResponse({"deleted_ids": ids, "memory_reset": True})
