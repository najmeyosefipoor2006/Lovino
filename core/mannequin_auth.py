import os
from urllib.parse import urlencode, urlsplit

from django.http import HttpResponseBadRequest, JsonResponse
from django.shortcuts import redirect
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET


@require_GET
@never_cache
def session_status(request):
    if not request.user.is_authenticated:
        return JsonResponse({"authenticated": False}, status=401)
    return JsonResponse({"authenticated": True, "username": request.user.get_username()})


@require_GET
@never_cache
def continue_to_mannequin(request):
    next_path = request.GET.get("next", "/body/")
    try:
        parts = urlsplit(next_path)
    except ValueError:
        return HttpResponseBadRequest("Invalid return path")
    if parts.scheme or parts.netloc or parts.path != "/body/" or "\\" in next_path:
        return HttpResponseBadRequest("Invalid return path")
    if not request.user.is_authenticated:
        continuation = request.path + "?" + urlencode({"next": next_path})
        return redirect("/auth/login/?" + urlencode({"next": continuation}))
    site_url = os.environ.get("MANNEQUIN_SITE_URL", "http://127.0.0.1:8011").rstrip("/")
    return redirect(site_url + next_path)
