"""Clean Django routes with legacy URL compatibility."""
from django.conf import settings
from django.urls import include, path, re_path
from django.views.generic import RedirectView
from django.views.static import serve

from . import app
from . import mannequin_auth


CLEAN_PAGES = [
    ("", app.index, "home"),
    ("about/", app.about_us, "about"),
    ("blog/", app.blog_main, "blog_main"),
    ("blog/post/", app.blog, "blog"),
    ("couple/", app.couple, "couple"),
    ("shop/", app.shop, "shop"),
    ("shop/checkout/", app.checkout, "checkout"),
    ("shop/success/", app.payment_success, "payment_success"),
    ("shop/failure/", app.payment_failure, "payment_failure"),
    ("dress/", app.dress, "dress"),
    ("dress/detail/", app.dress_one, "dress_one"),
    ("auth/login/", app.login, "login"),
    ("auth/register/", app.register, "register"),
    ("auth/logout/", app.logout, "logout"),
    ("account/profile/", app.profile, "profile"),
    ("account/profile/edit/", app.edit_profile, "edit_profile"),
    ("account/orders/", app.order_history, "order_history"),
    ("account/orders/detail/", app.order_detail, "order_detail"),
    ("quiz/", app.quiz, "quiz"),
    ("quiz/result/", app.result, "result"),
    ("centers/", app.tropy, "centers"),
    ("centers/main/", app.tropymain_center, "center_main"),
    ("centers/list/", app.tropy_centers, "center_list"),
    ("know-me/", app.know_me, "know_me"),
    ("games/guess/", app.guss_game, "guess_game"),
    ("games/risk/", app.risk_game, "risk_game"),
    ("games/sich/", app.sich_game, "sich_game"),
    ("rules/", app.rules, "rules"),
    ("not-found/", app.not_found, "not_found"),
    ("api/user-info/", app.save_user_info, "save_user_info"),
]

urlpatterns = [path(route, view, name=name) for route, view, name in CLEAN_PAGES]
urlpatterns += [
    path("auth/mannequin/session/", mannequin_auth.session_status, name="mannequin_session"),
    path("auth/mannequin/continue/", mannequin_auth.continue_to_mannequin, name="mannequin_continue"),
    path("ai-chat/", include("ai_chat.urls")),
    path("wedding/", include("weddings.urls")),
    path("accounts/", include("accounts.urls")),
    path("catalog/", include(("catalog.urls", "catalog"), namespace="catalog")),
    path("assistant/", include("assistant.urls")),
    path("makeup/", include("face_makeup.urls")),
]

LEGACY_REDIRECTS = {
    "index.php": "/",
    "about_us.php": "/about/",
    "blog-main.php": "/blog/",
    "blog.php": "/blog/post/",
    "checkOut.php": "/shop/checkout/",
    "checkout.php": "/shop/checkout/",
    "couple.php": "/couple/",
    "dress-one.php": "/dress/detail/",
    "dress.php": "/dress/",
    "edit-profile.php": "/account/profile/edit/",
    "guss_game.php": "/games/guess/",
    "know_me.php": "/know-me/",
    "login.php": "/auth/login/",
    "logout.php": "/auth/logout/",
    "NotFound.php": "/not-found/",
    "order-history.php": "/account/orders/",
    "get-order-detail.php": "/account/orders/detail/",
    "payment-failure.php": "/shop/failure/",
    "payment-success.php": "/shop/success/",
    "profile.php": "/account/profile/",
    "quiz.php": "/quiz/",
    "register.php": "/auth/register/",
    "result.php": "/quiz/result/",
    "risk_game.php": "/games/risk/",
    "rules.php": "/rules/",
    "shop.php": "/shop/",
    "sich_game.php": "/games/sich/",
    "tropy.php": "/centers/",
    "tropymain-center.php": "/centers/main/",
    "tropy_centers.php": "/centers/list/",
}

PAGES = [(route, None) for route in LEGACY_REDIRECTS]
for route, target in LEGACY_REDIRECTS.items():
    urlpatterns.append(
        path(route, RedirectView.as_view(url=target, permanent=True, query_string=True))
    )

# This endpoint accepts POST requests, so it stays direct for old integrations;
# the clean API endpoint above is used by the converted application.
urlpatterns.append(path("save-user-info.php", app.save_user_info))

for folder in settings.LEGACY_ASSET_DIRS:
    urlpatterns.append(
        re_path(
            r"^%s/(?P<path>.*)$" % folder,
            serve,
            {"document_root": settings.BASE_DIR / folder},
        )
    )
