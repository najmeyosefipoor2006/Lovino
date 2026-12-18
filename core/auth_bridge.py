from django.contrib.auth import get_user_model, login
from django.contrib.auth.views import PasswordChangeView
from django.db import transaction


def login_legacy_user(request, legacy_user, password):
    from accounts.views import adopt_guest_history

    with transaction.atomic():
        legacy_user = type(legacy_user).objects.select_for_update().get(pk=legacy_user.pk)
        if legacy_user.auth_user_id:
            auth_user = legacy_user.auth_user
            if not auth_user.is_active:
                return False
        else:
            if get_user_model().objects.filter(username=legacy_user.username).exists():
                return False
            auth_user = get_user_model().objects.create_user(username=legacy_user.username, password=password)
            legacy_user.auth_user = auth_user
            legacy_user.save(update_fields=["auth_user"])
        adopt_guest_history(request, auth_user)
        login(request, auth_user, backend="django.contrib.auth.backends.ModelBackend")
    return True


class LegacySessionMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.user.is_authenticated:
            legacy = getattr(request.user, "legacy_account", None)
            if legacy:
                request.session["user_id"] = legacy.pk
                request.session["username"] = legacy.username
            else:
                request.session.pop("user_id", None)
                request.session.pop("username", None)
        else:
            request.session.pop("user_id", None)
            request.session.pop("username", None)
        return self.get_response(request)


class SharedPasswordChangeView(PasswordChangeView):
    def form_valid(self, form):
        with transaction.atomic():
            response = super().form_valid(form)
            legacy = getattr(self.request.user, "legacy_account", None)
            if legacy:
                legacy.password = self.request.user.password
                legacy.save(update_fields=["password"])
        return response
