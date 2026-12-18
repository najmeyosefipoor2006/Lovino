"""Request every route with the Django test client and report the status."""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "core.settings")

import django

django.setup()

from django.test import Client  # noqa: E402

from core.app import User  # noqa: E402

ANONYMOUS = [
    "/",
    "/about/",
    "/blog/",
    "/blog/post/",
    "/blog/post/?id=3",
    "/couple/",
    "/dress/",
    "/dress/detail/",
    "/dress/detail/?id=7",
    "/games/guess/",
    "/know-me/",
    "/auth/login/",
    "/not-found/",
    "/auth/register/",
    "/quiz/result/",
    "/games/risk/",
    "/rules/",
    "/shop/",
    "/games/sich/",
    "/centers/",
    "/centers/list/",
    "/centers/main/",
    "/img/logo.png",
    "/img/logoo.png",
    "/fonts/Vazirmatn-Regular.woff2",
    "/bootstrap/css/bootstrap.min.css",
    "/bootstrap/js/bootstrap.bundle.min.js",
]

AUTHENTICATED = [
    "/account/profile/",
    "/account/profile/edit/",
    "/account/orders/",
    "/quiz/",
    "/quiz/?action=get_result&id=27",
    "/shop/failure/",
    "/account/orders/detail/?id=5",
]


def check(client, urls, expected=(200, 302)):
    failures = []
    for url in urls:
        response = client.get(url)
        status = response.status_code
        flag = "ok " if status in expected else "FAIL"
        if status not in expected:
            failures.append((url, status))
        print("%s %-46s %s" % (flag, url, status))
    return failures


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    failures = check(Client(), ANONYMOUS)

    for route in ("/about/", "/blog/", "/shop/", "/dress/", "/centers/list/"):
        body = Client().get(route).content.decode("utf-8")
        if not all(asset in body for asset in (
            'src="/img/logoo.png"',
            'href="/bootstrap/css/bootstrap.min.css"',
            '/fonts/Vazirmatn-Regular.woff2',
        )):
            failures.append((route + " asset paths", "missing"))

    print("\n-- cart flow --")
    cart = Client()
    failures += check(cart, ["/shop/?add=1", "/shop/?add=2", "/shop/", "/shop/checkout/"])

    print("\n-- logged in --")
    user = User.objects.get(username="hanieh1")
    session_client = Client()
    session = session_client.session
    session["user_id"] = user.id
    session["username"] = user.username
    session.save()
    failures += check(session_client, AUTHENTICATED)

    print("\n%d failure(s)" % len(failures))
    for url, status in failures:
        print("  %s -> %s" % (url, status))
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
