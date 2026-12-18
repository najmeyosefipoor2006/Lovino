"""All backend logic ported from the legacy PHP pages.

Each old page kept its business logic inline; those blocks are collected here
as Django models, helpers and views so the converted templates stay
presentation-only.
"""
import json
from urllib.parse import urlencode

from django.db import IntegrityError, models, transaction
from django.http import Http404, JsonResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_http_methods

from . import data


# ===== مدل‌ها (برگردان mm.sql) =====
class User(models.Model):
    GENDER_CHOICES = [("male", "male"), ("female", "female"), ("other", "other")]

    username = models.CharField(max_length=50, unique=True)
    phone = models.CharField(max_length=15)
    gender = models.CharField(max_length=10, choices=GENDER_CHOICES, default="other")
    password = models.CharField(max_length=255)
    auth_user = models.OneToOneField("auth.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="legacy_account")
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "users"

    def __str__(self):
        return self.username


class Order(models.Model):
    STATUS_CHOICES = [
        ("pending", "pending"),
        ("shipping", "shipping"),
        ("delivered", "delivered"),
        ("canceled", "canceled"),
    ]

    user_id = models.IntegerField()
    order_date = models.DateTimeField(default=timezone.now)
    total = models.DecimalField(max_digits=15, decimal_places=2)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default="pending")
    items_count = models.IntegerField(default=0)
    shipping_name = models.CharField(max_length=120, blank=True, default="")
    shipping_phone = models.CharField(max_length=15, blank=True, default="")
    shipping_address = models.TextField(blank=True, default="")
    shipping_city = models.CharField(max_length=120, blank=True, default="")
    shipping_postal_code = models.CharField(max_length=20, blank=True, default="")

    class Meta:
        db_table = "orders"


class OrderItem(models.Model):
    order_id = models.IntegerField()
    product_name = models.CharField(max_length=255)
    quantity = models.IntegerField(default=1)
    price = models.DecimalField(max_digits=15, decimal_places=2)

    class Meta:
        db_table = "order_items"


class Quiz(models.Model):
    user_id = models.IntegerField()
    code = models.CharField(max_length=50, null=True, blank=True)
    profile_json = models.TextField()
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "quizzes"


# ===== کمکی‌ها =====
GENDER_TEXT = {"male": "مرد", "female": "زن", "other": "سایر"}

STATUS_TEXT = {
    "delivered": "✅ تحویل شده",
    "shipping": "🚚 در حال ارسال",
    "pending": "⏳ در انتظار پرداخت",
    "canceled": "❌ لغو شده",
}

FA_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789")


def number_format(value):
    """PHP number_format() with no decimals."""
    return "{:,}".format(int(round(float(value))))


def format_datetime(value, fmt):
    """Format a datetime, tolerating both aware and naive values."""
    if timezone.is_aware(value):
        value = timezone.localtime(value)
    return value.strftime(fmt)


def to_persian_date(value):
    """Mirrors the legacy toPersianDate(): date('Y/m/d H:i')."""
    if not value:
        return "نامشخص"
    return format_datetime(value, "%Y/%m/%d %H:%M")


def hash_password(raw):
    from django.contrib.auth.hashers import make_password

    return make_password(raw)


def verify_password(raw, stored):
    """Accepts Django hashes and the legacy PHP bcrypt ($2y$) hashes."""
    from django.contrib.auth.hashers import check_password

    if stored.startswith(("$2y$", "$2a$", "$2b$")):
        import bcrypt

        normalized = "$2b$" + stored[4:]
        try:
            return bcrypt.checkpw(raw.encode("utf-8"), normalized.encode("utf-8"))
        except ValueError:
            return False
    return check_password(raw, stored)


def current_user(request):
    user_id = request.session.get("user_id")
    if not user_id:
        return None
    return User.objects.filter(id=user_id).first()


def legacy_session(request):
    """Context processor exposing what header.php read from $_SESSION."""
    cart = request.session.get("cart", {}) if hasattr(request, "session") else {}
    return {
        "session_user_id": request.session.get("user_id"),
        "session_username": request.session.get("username"),
        "cart_count": sum(item["quantity"] for item in cart.values()),
    }


def cart_summary(request):
    """Returns (items, total_price, total_items) like the PHP cart loops."""
    cart = request.session.get("cart", {})
    items = []
    total_price = 0
    total_items = 0
    for product_id, item in cart.items():
        line_total = item["price"] * item["quantity"]
        items.append(
            dict(
                item,
                id=int(product_id),
                line_total_fmt=number_format(line_total),
                price_fmt=number_format(item["price"]),
            )
        )
        total_price += line_total
        total_items += item["quantity"]
    return items, total_price, total_items


def store_order(request, status, shipping):
    """Create one order and its items in a single transaction."""
    items, total_price, total_items = cart_summary(request)
    saved = False
    if request.session.get("user_id") and items:
        with transaction.atomic():
            order = Order.objects.create(
                user_id=request.session["user_id"],
                order_date=timezone.now(),
                total=total_price,
                status=status,
                items_count=total_items,
                **shipping,
            )
            OrderItem.objects.bulk_create(
                [
                    OrderItem(
                        order_id=order.id,
                        product_name=item["name"],
                        quantity=item["quantity"],
                        price=item["price"],
                    )
                    for item in items
                ]
            )
        saved = True
        request.session["cart"] = {}
    return items, total_price, total_items, saved


# ===== صفحات ایستا =====
def static_page(template_name):
    def view(request):
        return render(request, template_name)

    view.__name__ = "view_" + template_name.replace(".html", "").replace("-", "_")
    return view


index = static_page("index.html")
about_us = static_page("about_us.html")
couple = static_page("couple.html")
dress = static_page("dress.html")
know_me = static_page("know_me.html")
not_found = static_page("NotFound.html")
result = static_page("result.html")
rules = static_page("rules.html")
guss_game = static_page("guss_game.html")
risk_game = static_page("risk_game.html")
sich_game = static_page("sich_game.html")
tropy_centers = static_page("tropy_centers.html")
tropymain_center = static_page("tropymain-center.html")


# ===== احراز هویت =====
@require_http_methods(["GET", "POST"])
def login(request):
    if request.session.get("user_id"):
        target = request.GET.get("next")
        if target and url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
            return redirect(target)
        return redirect("/")

    error = ""
    if request.method == "POST":
        username = (request.POST.get("username") or "").strip()
        password = request.POST.get("password") or ""
        if not username or not password:
            error = "لطفاً نام کاربری و رمز عبور را وارد کنید."
        else:
            user = User.objects.filter(username=username).first()
            if user and verify_password(password, user.password):
                from .auth_bridge import login_legacy_user
                if not login_legacy_user(request, user, password):
                    return render(request, "login.html", {"error": "اتصال حساب ممکن نیست؛ با مدیر سایت تماس بگیرید."})
                request.session["user_id"] = user.id
                request.session["username"] = user.username
                request.session["success_message"] = (
                    "🎉 خوش آمدید %s! با موفقیت وارد شدید." % user.username
                )
                target = request.POST.get("next") or request.GET.get("next")
                if target and url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
                    return redirect(target)
                return redirect("/account/profile/")
            error = "نام کاربری یا رمز عبور اشتباه است."
    return render(request, "login.html", {"error": error, "next": request.POST.get("next") or request.GET.get("next", "")})


@require_http_methods(["GET", "POST"])
def register(request):
    if request.session.get("user_id"):
        return redirect("/")

    next_target = request.POST.get("next") or request.GET.get("next", "")
    error = ""
    username = phone = ""
    gender = None
    if request.method == "POST":
        username = (request.POST.get("username") or "").strip()
        phone = (request.POST.get("phone") or "").strip()
        gender = request.POST.get("gender") or "other"
        password = request.POST.get("password") or ""
        confirm_password = request.POST.get("confirm_password") or ""

        if not username or not phone or not password:
            error = "لطفاً تمام فیلدهای الزامی را پر کنید."
        elif len(username) < 3:
            error = "نام کاربری باید حداقل ۳ کاراکتر باشد."
        elif len(phone) < 10:
            error = "شماره تلفن معتبر وارد کنید."
        elif len(password) < 4:
            error = "رمز عبور باید حداقل ۴ کاراکتر باشد."
        elif password != confirm_password:
            error = "رمز عبور و تکرار آن مطابقت ندارند."
        elif User.objects.filter(username=username).exists():
            error = "این نام کاربری قبلاً ثبت شده است. نام دیگری انتخاب کنید."
        else:
            User.objects.create(
                username=username,
                phone=phone,
                gender=gender,
                password=hash_password(password),
                created_at=timezone.now(),
            )
            request.session["success_message"] = (
                "✅ ثبت نام شما با موفقیت انجام شد! خوش آمدید."
            )
            return redirect("/auth/login/?" + urlencode({"next": next_target}) if next_target else "/auth/login/")

    return render(
        request,
        "register.html",
        {
            "error": error,
            "success": "",
            "username": username,
            "phone": phone,
            "gender": gender,
            "next": next_target,
        },
    )


def logout(request):
    request.session.flush()
    return redirect("/auth/login/")


def profile(request):
    user = current_user(request)
    if not user:
        request.session.flush()
        return redirect("/auth/login/")

    quiz_results = [
        {
            "id": quiz_row.id,
            "code": quiz_row.code,
            "created_at": to_persian_date(quiz_row.created_at),
        }
        for quiz_row in Quiz.objects.filter(user_id=user.id).order_by("-created_at")
    ]
    return render(
        request,
        "profile.html",
        {
            "user": user,
            "user_id": user.id,
            "genderText": GENDER_TEXT.get(user.gender, "سایر"),
            "created_at_fa": to_persian_date(user.created_at),
            "quizResults": quiz_results,
        },
    )


@require_http_methods(["GET", "POST"])
def edit_profile(request):
    user = current_user(request)
    if not user:
        request.session.flush()
        return redirect("/auth/login/")

    message = ""
    error = ""
    if request.method == "POST" and "edit_profile" in request.POST:
        new_username = (request.POST.get("username") or "").strip()
        new_phone = (request.POST.get("phone") or "").strip()
        new_gender = request.POST.get("gender") or user.gender

        errors = []
        if not new_username:
            errors.append("نام کاربری نمی‌تواند خالی باشد")
        if not new_phone:
            errors.append("شماره تلفن نمی‌تواند خالی باشد")
        if new_gender not in dict(User.GENDER_CHOICES):
            errors.append("جنسیت نامعتبر است")
        if new_username != user.username and User.objects.filter(username=new_username).exists():
            errors.append("این نام کاربری قبلاً ثبت شده است")

        if errors:
            error = "❌ " + "<br>".join(errors)
        else:
            user.username = new_username
            user.phone = new_phone
            user.gender = new_gender
            try:
                with transaction.atomic():
                    user.save(update_fields=["username", "phone", "gender"])
                    if user.auth_user_id:
                        user.auth_user.username = new_username
                        user.auth_user.save(update_fields=["username"])
            except IntegrityError:
                error = "این نام کاربری قبلاً ثبت شده است"
            else:
                request.session["username"] = new_username
                message = "✅ اطلاعات شما با موفقیت به‌روزرسانی شد!"

    return render(
        request,
        "edit-profile.html",
        {
            "user": user,
            "genderText": GENDER_TEXT.get(user.gender, "سایر"),
            "created_at_fa": to_persian_date(user.created_at),
            "message": message,
            "error": error,
        },
    )


# ===== فروشگاه و سبد خرید =====
def shop(request):
    cart = request.session.get("cart", {})

    add_id = request.GET.get("add")
    if add_id is not None:
        try:
            product_id = int(add_id or 0)
        except ValueError:
            product_id = 0
        product = data.ALL_PRODUCTS.get(product_id)
        if product:
            key = str(product_id)
            if key in cart:
                cart[key]["quantity"] += 1
            else:
                cart[key] = {
                    "quantity": 1,
                    "name": product["name"],
                    "price": product["price"],
                    "image": product["image"],
                    "category": product["category"],
                }
            request.session["cart"] = cart
        if request.GET.get("from") == "single":
            return redirect("/dress/detail/?id=%d&added=1" % product_id)
        return redirect("/shop/?added=1")

    remove_id = request.GET.get("remove")
    if remove_id is not None:
        try:
            cart.pop(str(int(remove_id or 0)), None)
        except ValueError:
            pass
        request.session["cart"] = cart
        return redirect("/shop/")

    if request.method == "POST" and "update_cart" in request.POST:
        for key, value in request.POST.items():
            if not key.startswith("quantity[") or not key.endswith("]"):
                continue
            product_id = key[len("quantity[") : -1]
            try:
                quantity = int(value or 0)
            except ValueError:
                continue
            if quantity > 0:
                if product_id in cart:
                    cart[product_id]["quantity"] = quantity
            else:
                cart.pop(product_id, None)
        request.session["cart"] = cart
        return redirect("/shop/")

    if request.GET.get("empty") is not None:
        request.session["cart"] = {}
        return redirect("/shop/?emptied=1")

    items, total_price, total_items = cart_summary(request)
    return render(
        request,
        "shop.html",
        {
            "cartItems": items,
            "totalPrice": number_format(total_price),
            "totalItems": total_items,
            "added": request.GET.get("added") is not None,
            "emptied": request.GET.get("emptied") is not None,
        },
    )


def dress_one(request):
    try:
        product_id = int(request.GET.get("id") or 1)
    except ValueError:
        return redirect("/dress/")
    product = data.PRODUCTS.get(product_id)
    if not product:
        return redirect("/dress/")

    discount = 0
    if product.get("old_price"):
        old_price = int(str(product["old_price"]).translate(FA_DIGITS).replace(",", ""))
        price = int(str(product["price"]).translate(FA_DIGITS).replace(",", ""))
        if old_price > 0 and price > 0:
            discount = round((old_price - price) / old_price * 100)

    images = [
        {"src": src, "number": index + 1, "active": index == 0}
        for index, src in enumerate(product["images"])
    ]
    details = [
        {"label": label, "value": value} for label, value in product["details"].items()
    ]
    comments = [
        dict(
            comment,
            stars="★" * comment["rating"] + "☆" * (5 - comment["rating"]),
            delay=0.4 + index * 0.1,
        )
        for index, comment in enumerate(data.PRODUCT_COMMENTS)
    ]

    return render(
        request,
        "dress-one.html",
        {
            "productId": product_id,
            "product": product,
            "images": images,
            "details": details,
            "comments": comments,
            "commentsCount": len(comments),
            "discount": discount,
            "stars": "★" * product["rating"] + "☆" * (5 - product["rating"]),
        },
    )


def checkout(request):
    items, total_price, total_items = cart_summary(request)
    if not items:
        return redirect("/shop/")

    return render(
        request,
        "checkOut.html",
        {
            "cartItems": items,
            "totalPrice": number_format(total_price),
            "totalItems": total_items,
        },
    )


@require_http_methods(["GET", "POST"])
def payment_success(request):
    user = current_user(request)
    if not user:
        return redirect("/auth/login/")
    if request.method == "GET":
        try:
            order_id = int(request.session.get("receipt_order_id"))
        except (ValueError, TypeError):
            return redirect("/shop/")
        order = Order.objects.filter(id=order_id, user_id=user.id).first()
        if not order:
            return redirect("/shop/")
        return render(
            request,
            "payment-success.html",
            {
                "totalPrice": number_format(order.total),
                "paymentDate": format_datetime(order.order_date, "%Y/%m/%d - %H:%M:%S"),
                "trackingCode": order.id,
            },
        )
    if not request.session.get("cart"):
            return redirect("/shop/")
    fields = {
        "shipping_name": " ".join(
            [request.POST.get("firstName", "").strip(), request.POST.get("lastName", "").strip()]
        ).strip(),
        "shipping_phone": request.POST.get("phone", "").strip(),
        "shipping_address": request.POST.get("address", "").strip(),
        "shipping_city": request.POST.get("city", "").strip(),
        "shipping_postal_code": request.POST.get("postalCode", "").strip(),
    }
    if not all(fields.values()):
        return redirect("/shop/checkout/")
    store_order(request, "pending", fields)
    request.session["receipt_order_id"] = (
        Order.objects.filter(user_id=user.id).order_by("-id").values_list("id", flat=True).first()
    )
    return redirect("/shop/success/")


def payment_failure(request):
    items, total_price, total_items = cart_summary(request)
    return render(
        request,
        "payment-failure.html",
        {
            "cartItems": items,
            "totalPrice": number_format(total_price),
            "totalItems": total_items,
        },
    )


def order_history(request):
    user = current_user(request)
    if not user:
        request.session.flush()
        return redirect("/auth/login/")

    orders = [
        {
            "id": order.id,
            "date": to_persian_date(order.order_date),
            "items_count": order.items_count,
            "total": number_format(order.total),
            "status_class": order.status if order.status in STATUS_TEXT else "pending",
            "status_text": STATUS_TEXT.get(order.status, STATUS_TEXT["pending"]),
        }
        for order in Order.objects.filter(user_id=user.id).order_by("-order_date")
    ]
    return render(
        request,
        "order-history.html",
        {"user": user, "orders": orders, "ordersCount": len(orders)},
    )


def order_detail(request):
    user = current_user(request)
    if not user:
        return JsonResponse({"success": False, "message": "لطفاً وارد حساب خود شوید."}, status=401)
    try:
        order_id = int(request.GET.get("id", ""))
    except (TypeError, ValueError):
        return JsonResponse({"success": False, "message": "شناسه سفارش نامعتبر است."}, status=400)
    order = Order.objects.filter(id=order_id, user_id=user.id).first()
    if not order:
        return JsonResponse({"success": False, "message": "سفارش پیدا نشد."}, status=404)
    items = list(
        OrderItem.objects.filter(order_id=order.id).values(
            "product_name", "quantity", "price"
        )
    )
    return JsonResponse(
        {
            "success": True,
            "items": items,
            "total": str(order.total),
            "status_text": STATUS_TEXT.get(order.status, STATUS_TEXT["pending"]),
        }
    )


@require_http_methods(["POST"])
def save_user_info(request):
    """Store non-payment checkout details only."""
    fields = [
        "firstName",
        "lastName",
        "phone",
        "email",
        "address",
        "city",
    ]
    if request.method == "POST":
        try:
            payload = json.loads(request.body.decode("utf-8") or "{}")
        except ValueError:
            payload = {}
        if not payload:
            payload = request.POST.dict()
        if payload:
            request.session["user_info"] = {key: payload.get(key, "") for key in fields}
            return JsonResponse({"success": True})
        return JsonResponse({"success": False, "message": "No data received"})



# ===== بلاگ =====
def blog_main(request):
    posts = [
        dict(
            post,
            delay=index * 0.08,
            link="/blog/post/" if post["link"] == "blog.php" else "/not-found/",
            cardClass="blog-card" if post["link"] == "blog.php" else "blog-card-notfound",
        )
        for index, post in enumerate(data.BLOG_POSTS)
    ]
    return render(request, "blog-main.html", {"blogPosts": posts})


def blog(request):
    try:
        post_id = int(request.GET.get("id") or 1)
    except ValueError:
        raise Http404("post not found")
    post = data.POSTS.get(post_id)
    if not post:
        raise Http404("post not found")
    return render(request, "blog.html", {"postId": post_id, "post": post})


# ===== مراکز مشاوره =====
def tropy(request):
    centers = []
    for index, center in enumerate(data.CENTERS, start=1):
        centers.append(
            {
                "image": center["image"],
                "name": center["name"],
                "number": "%02d" % index,
                "delay": index * 0.08,
                "link": "/centers/main/" if index == 1 else "/not-found/",
                "cardClass": "center-card"
                if index == 1
                else "center-card center-card-notfound",
            }
        )
    return render(request, "tropy.html", {"centers": centers})


# ===== تست شخصیت =====
def quiz(request):
    if not request.session.get("user_id"):
        return redirect("/auth/login/")

    action = request.GET.get("action")

    if request.method == "POST" and action == "save_quiz":
        try:
            payload = json.loads(request.body.decode("utf-8") or "")
        except ValueError:
            payload = None
        if not isinstance(payload, dict) or not payload:
            return JsonResponse({"success": False, "error": "invalid_json"}, status=400)
        created = Quiz.objects.create(
            user_id=request.session.get("user_id", 0),
            code=payload.get("code"),
            profile_json=json.dumps(payload, ensure_ascii=False),
            created_at=timezone.now(),
        )
        return JsonResponse({"success": True, "quiz_id": created.id})

    if request.method == "GET" and action == "get_result":
        try:
            quiz_id = int(request.GET.get("id") or 0)
        except ValueError:
            quiz_id = 0
        if quiz_id <= 0:
            return JsonResponse({"success": False, "message": "invalid_id"})
        row = Quiz.objects.filter(id=quiz_id, user_id=request.session["user_id"]).first()
        if not row:
            return JsonResponse({"success": False, "message": "Result not found"})
        return JsonResponse({"success": True, "profile": json.loads(row.profile_json)})

    if request.method == "GET" and action == "get_profile_by_code":
        code = request.GET.get("code") or ""
        if not code:
            return JsonResponse({"success": False, "message": "invalid_code"})
        # The legacy page looked this up by row id despite the parameter name.
        row = Quiz.objects.filter(id=code, user_id=request.session["user_id"]).first() if code.isdigit() else None
        if not row:
            return JsonResponse({"success": False, "message": "profile_not_found"})
        return JsonResponse({"success": True, "profile": json.loads(row.profile_json)})

    return render(request, "quiz.html")
