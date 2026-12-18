"""کلاینت بسیار سبک Ollama فقط با urllib استاندارد (بدون وابستگی خارجی، بدون کلید API)."""

import json
import urllib.error
import urllib.request
from typing import List, Dict

from django.conf import settings

OLLAMA_CHAT_URL = getattr(settings, "WEDDING_AI_OLLAMA_URL", "http://127.0.0.1:11434/api/chat")
OLLAMA_MODEL = getattr(settings, "WEDDING_AI_MODEL", "qwen3:4b")
OLLAMA_TIMEOUT = getattr(settings, "WEDDING_AI_TIMEOUT", 90)
MAX_OUTPUT_CHARS = 12000


class OllamaUnavailableError(Exception):
    """سرویس Ollama در دسترس نیست."""


class OllamaModelError(Exception):
    """مدل درخواستی روی Ollama نصب/در دسترس نیست."""


def _strip_thinking(content: str) -> str:
    """
    حذف بلوک thinking مدل‌های reasoning مثل qwen3.

    این مدل‌ها پاسخ را به شکل زیر برمی‌گردانند:
        <think>
        ... متن thinking ...
        </think>

        ... پاسخ واقعی ...

    یا فقط بخش thinking را داخل content می‌گذارند بدون تگ باز.
    """
    if not content:
        return ""

    # حالت ۱: بلوک کامل <think>...</think>
    if "</think>" in content:
        content = content.split("</think>", 1)[1].strip()

    # حالت ۲: تگ باز بدون بسته — یعنی پاسخ واقعی نیامده
    elif "<think>" in content:
        content = ""

    return content.strip()


def ask_ollama(messages: List[Dict[str, str]], schema=None) -> str:
    """ارسال درخواست chat با stream=False و برگرداندن متن پاسخ (حداکثر 1800 نویسه)."""
    payload = {
        "model": settings.WEDDING_AI_MODEL,
        "messages": messages,
        "stream": False,
        "think": False,
        "options": {"temperature": 0.3, "repeat_penalty": 1.18, "top_p": 0.85, "num_predict": 1200, "num_ctx": 8192},
    }
    if not settings.WEDDING_AI_ENABLED:
        raise OllamaUnavailableError("مدل هوش مصنوعی غیرفعال است.")
    if schema is not None:
        payload["format"] = schema
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        settings.WEDDING_AI_OLLAMA_URL,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=settings.WEDDING_AI_TIMEOUT) as resp:
            body = resp.read(262145).decode("utf-8", errors="replace")
            if len(body) > 262144:
                raise OllamaUnavailableError("پاسخ مدل بیش از حد بزرگ است.")
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            detail = exc.read().decode("utf-8", errors="replace")[:300]
        except Exception:
            pass
        if exc.code == 404:
            raise OllamaModelError(
                "مدل «%s» روی Ollama پیدا نشد. لطفاً در CMD دستور «ollama pull %s» را اجرا کنید."
                % (OLLAMA_MODEL, OLLAMA_MODEL)
            ) from exc
        raise OllamaUnavailableError(
            "سرویس Ollama خطا برگرداند (کد %s). %s" % (exc.code, detail)
        ) from exc
    except urllib.error.URLError as exc:
        raise OllamaUnavailableError(
            "اتصال به Ollama برقرار نشد. لطفاً مطمئن شوید Ollama اجرا است؛ در CMD دستور «ollama serve» یا اجرای برنامه Ollama را انجام دهید و دوباره تلاش کنید."
        ) from exc
    except TimeoutError as exc:
        raise OllamaUnavailableError(
            "پاسخ Ollama بیش از حد منتظر ماند (وقت تمام شد). مدل ممکن است مشغول باشد؛ چند لحظه بعد دوباره تلاش کنید."
        ) from exc

    try:
        data_json = json.loads(body)
    except json.JSONDecodeError as exc:
        raise OllamaUnavailableError("پاسخ نامعتبر از Ollama دریافت شد.") from exc

    content = ""
    if not isinstance(data_json, dict) or data_json.get("error"):
        raise OllamaUnavailableError("پاسخ نامعتبر از مدل دریافت شد.")
    message = data_json.get("message")
    if isinstance(message, dict):
        content = message.get("content") or ""
    if not content:
        content = data_json.get("response") or ""

    # ← حذف بلوک thinking قبل از بازگرداندن پاسخ
    if not isinstance(content, str):
        raise OllamaUnavailableError("متن پاسخ مدل معتبر نیست.")
    content = _strip_thinking(content)

    if not content:
        raise OllamaUnavailableError("پاسخی از مدل دریافت نشد. لطفاً دوباره تلاش کنید.")

    if len(content) > MAX_OUTPUT_CHARS:
        raise OllamaUnavailableError("پاسخ مدل بیش از حد بزرگ است.")
    return content
