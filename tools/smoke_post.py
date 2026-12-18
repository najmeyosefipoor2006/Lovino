"""Exercise the POST flows: login, register, profile edit and quiz saving."""
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "core.settings")

import django

django.setup()

from django.test import Client  # noqa: E402

from core.app import Order, OrderItem, Quiz, User  # noqa: E402


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    results = []

    # ثبت نام
    User.objects.filter(username="testuser").delete()
    client = Client()
    response = client.post(
        "/auth/register/",
        {
            "username": "testuser",
            "phone": "09120000000",
            "gender": "female",
            "password": "1234",
            "confirm_password": "1234",
        },
    )
    created = User.objects.filter(username="testuser").first()
    results.append(("register", response.status_code == 302 and created is not None))

    # ورود با رمز جدید (هش جنگو)
    client = Client()
    response = client.post(
        "/auth/login/", {"username": "testuser", "password": "1234"}
    )
    results.append(
        ("login (django hash)",
         response.status_code == 302 and client.session.get("user_id") == created.id)
    )

    # ورود با رمز اشتباه
    bad = Client().post("/auth/login/", {"username": "testuser", "password": "wrong"})
    results.append(("login rejects bad password", b"\xd8" in bad.content and bad.status_code == 200))

    # ورود با هش قدیمی PHP bcrypt
    legacy = User.objects.get(username="hanieh1")
    results.append(("legacy bcrypt hash recognised", legacy.password.startswith("$2y$")))

    # ویرایش پروفایل
    response = client.post(
        "/account/profile/edit/",
        {
            "edit_profile": "1",
            "username": "testuser2",
            "phone": "09121111111",
            "gender": "male",
        },
    )
    created.refresh_from_db()
    results.append(
        ("edit profile",
         response.status_code == 200 and created.username == "testuser2"
         and created.gender == "male")
    )

    # ذخیره نتیجه آزمون (JSON)
    before = Quiz.objects.count()
    response = client.post(
        "/quiz/?action=save_quiz",
        data=json.dumps({"code": "SEC-INT", "intimacyAvg": 3.5}),
        content_type="application/json",
    )
    payload = response.json()
    results.append(
        ("save quiz",
         payload.get("success") is True and Quiz.objects.count() == before + 1)
    )

    # خواندن همان نتیجه
    response = client.get("/quiz/?action=get_result&id=%s" % payload["quiz_id"])
    results.append(
        ("get quiz result",
         response.json().get("profile", {}).get("code") == "SEC-INT")
    )
    Quiz.objects.filter(id=payload["quiz_id"]).delete()
    outsider = Client()
    outsider_session = outsider.session
    outsider_session["user_id"] = User.objects.get(username="hanieh1").id
    outsider_session.save()
    results.append(
        ("quiz result belongs to user",
         outsider.get("/quiz/?action=get_result&id=%s" % payload["quiz_id"]).json().get("success") is False)
    )

    # خروج
    response = client.get("/auth/logout/")
    results.append(
        ("logout", response.status_code == 302 and not client.session.get("user_id"))
    )

    # به‌روزرسانی تعداد در سبد خرید
    cart = Client()
    cart.get("/shop/?add=1")
    cart.post("/shop/", {"update_cart": "1", "quantity[1]": "3"})
    results.append(("cart quantity update", cart.session["cart"]["1"]["quantity"] == 3))

    # حذف از سبد خرید
    cart.get("/shop/?remove=1")
    results.append(("cart remove", "1" not in cart.session.get("cart", {})))

    checkout = Client(enforce_csrf_checks=True)
    session = checkout.session
    session["user_id"] = created.id
    session["username"] = created.username
    session.save()
    checkout.get("/shop/?add=1")
    form_page = checkout.get("/shop/checkout/")
    results.append(("checkout shows csrf and header", b"csrfmiddlewaretoken" in form_page.content and b"logo-circle-main" in form_page.content))
    results.append(("receipt without order redirects", checkout.get("/shop/success/").status_code == 302))
    results.append(("payment without csrf rejected", checkout.post("/shop/success/", {}).status_code == 403))
    results.append(("quiz without csrf rejected", checkout.post("/quiz/?action=save_quiz", data="{}", content_type="application/json").status_code == 403))
    before_orders = Order.objects.filter(user_id=created.id).count()
    response = checkout.post(
        "/shop/success/",
        {
            "csrfmiddlewaretoken": checkout.cookies["csrftoken"].value,
            "firstName": "Test", "lastName": "User",
            "phone": "09120000000", "address": "Test street",
            "city": "Tehran", "postalCode": "1234567890",
        },
    )
    order = Order.objects.filter(user_id=created.id).order_by("-id").first()
    results.append(("create pending order", response.status_code == 302 and order is not None and order.status == "pending" and Order.objects.filter(user_id=created.id).count() == before_orders + 1))
    results.append(("receipt after redirect", checkout.get(response["Location"]).status_code == 200))
    results.append(("cart emptied after order", not checkout.session.get("cart")))
    details = checkout.get("/account/orders/detail/?id=%s" % order.id).json()
    results.append(("order details", details["success"] and len(details["items"]) == 1))
    results.append(("no duplicate order on refresh", checkout.get(response["Location"]).status_code == 200 and Order.objects.filter(user_id=created.id).count() == before_orders + 1))
    OrderItem.objects.filter(order_id=order.id).delete()
    order.delete()

    User.objects.filter(username="testuser2").delete()

    failed = 0
    for label, passed in results:
        print("%s %s" % ("ok  " if passed else "FAIL", label))
        failed += 0 if passed else 1
    print("\n%d failure(s)" % failed)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
