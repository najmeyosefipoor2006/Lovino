import json
import time
import urllib.error
import urllib.request

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Check the configured Ollama server and optional real Persian dialogue probe."

    def add_arguments(self, parser):
        parser.add_argument("--probe", action="store_true")
        parser.add_argument("--raw", action="store_true", help="Print the model response for the synthetic probe only.")

    def handle(self, *args, **options):
        if settings.WEDDING_AI_PROVIDER == "compatible":
            if not all([settings.WEDDING_AI_API_URL, settings.WEDDING_AI_API_KEY, settings.WEDDING_AI_API_MODEL]):
                raise CommandError("Set WEDDING_AI_API_URL, WEDDING_AI_API_KEY and WEDDING_AI_API_MODEL.")
            if not options["probe"]:
                self.stdout.write("Remote provider configured; use --probe to test a synthetic message.")
                return
            from ai_chat.model_client import ask_model
            from ai_chat.prompts import RESPONSE_SCHEMA, SYSTEM_PROMPT
            from ai_chat.ollama_client import OllamaUnavailableError
            try:
                data = json.loads(ask_model([{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": "برای انتخاب عکاس عروسی چه سوال‌هایی بپرسم؟"}], RESPONSE_SCHEMA))
                if not isinstance(data, dict) or not data.get("reply"):
                    raise ValueError
            except (OllamaUnavailableError, ValueError) as exc:
                raise CommandError("Remote probe failed; review provider configuration.") from exc
            self.stdout.write(self.style.SUCCESS("Remote provider returned structured advice."))
            if options["raw"]:
                self.stdout.write(data["reply"])
            return
        url = settings.WEDDING_AI_OLLAMA_URL.rsplit("/api/", 1)[0] + "/api/tags"
        try:
            with urllib.request.urlopen(url, timeout=5) as response:
                data = json.load(response)
        except (urllib.error.URLError, TimeoutError, ValueError) as exc:
            raise CommandError("Ollama is unavailable; start the local server.") from exc
        models = {row.get("name") for row in data.get("models", [])}
        if settings.WEDDING_AI_MODEL not in models:
            raise CommandError(f"Configured model is not installed: {settings.WEDDING_AI_MODEL}")
        self.stdout.write(self.style.SUCCESS(f"Ollama ready: {settings.WEDDING_AI_MODEL}"))
        if options["probe"]:
            from ai_chat.engine import process_message
            from unittest.mock import patch
            from ai_chat.ollama_client import ask_ollama

            def probe_client(*args, **kwargs):
                response = ask_ollama(*args, **kwargs)
                if options["raw"]:
                    self.stdout.write(response)
                return response

            start = time.monotonic()
            with patch("ai_chat.engine.ask_ollama", side_effect=probe_client):
                result = process_message("برای هماهنگی روز عروسی چه کارهایی انجام بدم؟", {})
            self.stdout.write(f"Mode: {result.payload.get('mode')}; elapsed: {time.monotonic()-start:.1f}s")
            self.stdout.write(result.content)
            if result.payload.get("mode") != "ai":
                raise CommandError("The real dialogue probe used local fallback; review model configuration.")
