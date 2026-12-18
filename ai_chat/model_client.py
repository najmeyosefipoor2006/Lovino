"""Explicit provider selection; remote credentials remain on the server."""
import json
import urllib.error
import urllib.parse
import urllib.request
from django.conf import settings
from .ollama_client import ask_ollama, OllamaUnavailableError, _strip_thinking, MAX_OUTPUT_CHARS


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def ask_model(messages, schema=None):
    if settings.WEDDING_AI_PROVIDER == "ollama":
        return ask_ollama(messages, schema)
    if not settings.WEDDING_AI_ENABLED:
        raise OllamaUnavailableError("مدل غیرفعال است.")
    if settings.WEDDING_AI_PROVIDER != "compatible":
        raise OllamaUnavailableError("نوع سرویس مدل معتبر نیست.")
    url = settings.WEDDING_AI_API_URL
    parsed = urllib.parse.urlsplit(url)
    loopback = parsed.hostname in {"localhost", "127.0.0.1", "::1"}
    if not parsed.hostname or parsed.username or parsed.password or parsed.fragment or (parsed.scheme != "https" and not (parsed.scheme == "http" and loopback)):
        raise OllamaUnavailableError("نشانی سرویس مدل معتبر نیست؛ برای سرویس بیرونی HTTPS لازم است.")
    if not settings.WEDDING_AI_API_KEY or not settings.WEDDING_AI_API_MODEL:
        raise OllamaUnavailableError("کلید و مدل سرویس تنظیم نشده‌اند.")
    payload = {"model": settings.WEDDING_AI_API_MODEL, "messages": messages, "stream": False, "store": False, "max_completion_tokens": settings.WEDDING_AI_MAX_TOKENS}
    if schema:
        payload["response_format"] = {"type": "json_schema", "json_schema": {"name": "wedding_reply", "strict": True, "schema": schema}} if settings.WEDDING_AI_STRICT_SCHEMA else {"type": "json_object"}
    request = urllib.request.Request(url, data=json.dumps(payload, ensure_ascii=False).encode("utf-8"), headers={"Content-Type": "application/json", "Authorization": "Bearer " + settings.WEDDING_AI_API_KEY}, method="POST")
    try:
        with urllib.request.build_opener(NoRedirect()).open(request, timeout=settings.WEDDING_AI_TIMEOUT) as response:
            body = response.read(262145)
        if len(body) > 262144:
            raise ValueError
        data = json.loads(body)
        result = data["choices"][0]
        if result.get("finish_reason") not in {None, "stop"} or result["message"].get("refusal"):
            raise ValueError
        content = result["message"]["content"]
        if not isinstance(content, str) or not content.strip() or len(content) > MAX_OUTPUT_CHARS:
            raise ValueError
        return _strip_thinking(content)
    except (urllib.error.URLError, TimeoutError, ValueError, KeyError, IndexError, TypeError) as exc:
        # Never expose provider errors, request content or bearer credentials.
        raise OllamaUnavailableError("پاسخ سرویس مدل دریافت نشد یا معتبر نبود.") from exc
