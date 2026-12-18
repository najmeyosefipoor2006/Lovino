import os

from django.conf import settings
from django.urls import reverse


def wedding_navigation(request):
    return {"mannequin_site_url": os.environ.get("MANNEQUIN_SITE_URL", "http://127.0.0.1:8011").rstrip("/"), "wedding_urls": {
        "chat": reverse("ai_chat:chat"), "planner": reverse("weddings:dashboard"),
        "planner_api": reverse("weddings:state").removesuffix("state/"),
        "economy": reverse("weddings:economy"), "privacy": reverse("accounts:privacy"),
        "catalog": reverse("catalog:service_list"),
        "messages": reverse("ai_chat:message_action", kwargs={"message_id": "00000000-0000-0000-0000-000000000000"}).replace("00000000-0000-0000-0000-000000000000/", ""),
        "main_site": settings.WEDDING_MAIN_SITE_URL if settings.WEDDING_MAIN_SITE_URL.startswith(("https://", "/")) and not settings.WEDDING_MAIN_SITE_URL.startswith("//") else "",
    }}
