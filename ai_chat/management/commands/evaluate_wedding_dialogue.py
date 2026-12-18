"""Reproducible synthetic conversation checks. Never exports user histories."""
import json
import time
from unittest.mock import patch
from django.core.management.base import BaseCommand, CommandError
from ai_chat.engine import process_message


class Command(BaseCommand):
    help = "Evaluate deterministic dialogue routes and optionally live Persian advice."

    def add_arguments(self, parser):
        parser.add_argument("--live", action="store_true")

    def handle(self, *args, **options):
        facts = {"budget":500_000_000,"guest_count":300,"city":"تهران"}
        interviewed = {**facts, "package_brief": {stage: True for stage in ("brief_services", "brief_features", "brief_priorities", "brief_lower")}}
        cases = [
            ("example_package", "پونصد میلیون بودجه دارم و سیصد نفر مهمون داریم تهرون؛ پکیج بچین", {}, lambda r: r.facts.get("budget") == 500_000_000 and r.pending_field == "brief_services" and not r.payload.get("package")),
            ("relative_scenario", "اگه ۲۰ نفر کمتر دعوت کنم؟", interviewed, lambda r: r.payload.get("package", {}).get("guest_count") == 280 and r.facts.get("guest_count") == 300),
            ("economy_guidance", "چطور هزینه‌ها رو کمتر کنم؟", facts, lambda r: r.payload.get("mode") == "economy"),
            ("privacy_request", "همه اطلاعاتم رو پاک کن", facts, lambda r: r.payload.get("mode") == "privacy"),
            ("thanks", "ممنونم", {}, lambda r: "بودجه" not in r.content and not r.pending_field),
        ]
        results = []
        for name, message, memory, check in cases:
            response = process_message(message, memory)
            results.append({"case": name, "passed": bool(check(response)), "mode": response.payload.get("mode", "local_route")})
        if options["live"]:
            from ai_chat.model_client import ask_model
            for name, message, required in [("photo_advice", "برای انتخاب عکاس عروسی چه سوال‌هایی بپرسم؟", ["قرارداد", "تحویل", "نور"]), ("family_budget", "خانواده‌ام مراسم خیلی بزرگ می‌خوان اما من بودجه‌اش رو ندارم؛ چطور باهاشون صحبت کنم؟", ["خانواده", "همسرت", "اولویت"])]:
                calls = []
                def capture(*args, **kwargs):
                    output = ask_model(*args, **kwargs)
                    calls.append(output)
                    return output
                started = time.monotonic()
                with patch("ai_chat.engine.ask_ollama", side_effect=capture):
                    response = process_message(message, facts)
                results.append({"case": name, "passed": response.payload.get("mode") in {"ai", "guide"} and all(word in response.content for word in required) and not response.payload.get("package"), "mode": response.payload.get("mode"), "model_called": bool(calls), "seconds": round(time.monotonic() - started, 1), "answer": response.content})
        self.stdout.write(json.dumps(results, ensure_ascii=False, indent=2))
        if any(not row["passed"] for row in results):
            raise CommandError("One or more dialogue checks failed. This is a limited smoke evaluation, not a guarantee of response quality.")
