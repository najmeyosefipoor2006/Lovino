from django.contrib.auth.views import LogoutView, PasswordChangeView, PasswordChangeDoneView
from django.urls import reverse_lazy
from django.urls import path
from .views import WeddingLoginView, signup
from . import privacy_views
from core.auth_bridge import SharedPasswordChangeView
from django.views.generic import RedirectView

app_name = "accounts"
urlpatterns = [
    path("login/", RedirectView.as_view(pattern_name="login", query_string=True), name="login"),
    path("signup/", RedirectView.as_view(pattern_name="register"), name="signup"),
    path("logout/", LogoutView.as_view(), name="logout"),
    path("password/change/", SharedPasswordChangeView.as_view(template_name="registration/password_change.html", success_url=reverse_lazy("accounts:password_change_done")), name="password_change"),
    path("password/changed/", PasswordChangeDoneView.as_view(template_name="registration/password_changed.html"), name="password_change_done"),
    path("privacy/", privacy_views.privacy, name="privacy"),
    path("api/privacy/", privacy_views.summary, name="privacy_summary"),
    path("api/privacy/export/", privacy_views.export_all, name="export_all"),
    path("api/privacy/erase/", privacy_views.erase, name="erase_data"),
    path("api/account/delete/", privacy_views.delete_account, name="delete_account"),
]
