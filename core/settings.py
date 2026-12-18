"""Django settings for the Lovino / شکوفه انرژی site.

This project is a port of a legacy PHP application. All view logic lives in
``core/app.py`` and the converted PHP pages live in ``templates/``.
"""
import os
import sys
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent
MAKEUP_DIR = BASE_DIR / "makeup"
sys.path.insert(0, str(MAKEUP_DIR))

DEBUG = os.environ.get("DJANGO_DEBUG", "1") == "1"
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY")
if not SECRET_KEY:
    if not DEBUG:
        raise ImproperlyConfigured("Set DJANGO_SECRET_KEY when DJANGO_DEBUG=0")
    SECRET_KEY = "dev-only-insecure-key-change-me-in-production"
ALLOWED_HOSTS = [
    host.strip()
    for host in os.environ.get(
        "DJANGO_ALLOWED_HOSTS", "127.0.0.1,localhost,testserver"
    ).split(",")
    if host.strip()
]

INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.messages",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.staticfiles",
    "core",
    "rest_framework", "django_filters", "accounts", "weddings", "catalog",
    "memory", "conversations", "budgeting", "assistant", "ai_chat",
    "face_makeup",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "core.auth_bridge.LegacySessionMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "core.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates", MAKEUP_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "core.app.legacy_session",
                "core.chat_context.wedding_navigation",
            ],
        },
    },
]

WSGI_APPLICATION = "core.wsgi.application"

# The legacy app shipped a MySQL dump (mm.sql). SQLite is the default so the
# project runs without a database server; set LOVINO_DB=mysql to use MySQL.
if os.environ.get("LOVINO_DB") == "mysql":
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.mysql",
            "NAME": os.environ.get("LOVINO_DB_NAME", "mm"),
            "USER": os.environ.get("LOVINO_DB_USER", "root"),
            "PASSWORD": os.environ.get("LOVINO_DB_PASSWORD", ""),
            "HOST": os.environ.get("LOVINO_DB_HOST", "localhost"),
            "PORT": os.environ.get("LOVINO_DB_PORT", "3306"),
            "OPTIONS": {"charset": "utf8mb4"},
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }

DEFAULT_AUTO_FIELD = "django.db.models.AutoField"

LANGUAGE_CODE = "fa"
TIME_ZONE = "Asia/Tehran"
USE_I18N = True
USE_TZ = False

# The legacy pages reference assets with relative paths such as
# ``img/dress/1.jpg`` and ``bootstrap/css/bootstrap.min.css``; core/urls.py
# serves those directories straight from the project root.
STATIC_URL = "static/"
LEGACY_ASSET_DIRS = ["img", "fonts", "bootstrap"]

SESSION_ENGINE = "django.contrib.sessions.backends.db"
APPEND_SLASH = False

STATICFILES_DIRS = [BASE_DIR / "static", MAKEUP_DIR / "static"]
LOGIN_URL = "accounts:login"
LOGIN_REDIRECT_URL = "ai_chat:chat"
WEDDING_MAIN_SITE_URL = "/"
WEDDING_ALLOW_ACCOUNT_DELETION = False
WEDDING_ALLOW_DEMO = os.getenv("WEDDING_ALLOW_DEMO", str(DEBUG)).lower() in {"true", "1", "yes"}
WEDDING_AI_OLLAMA_URL = os.getenv("WEDDING_AI_OLLAMA_URL", "http://127.0.0.1:11434/api/chat")
WEDDING_AI_MODEL = os.getenv("WEDDING_AI_MODEL", "qwen2.5:3b")
WEDDING_AI_TIMEOUT = int(os.getenv("WEDDING_AI_TIMEOUT", "90"))
WEDDING_AI_ENABLED = os.getenv("WEDDING_AI_ENABLED", "true").lower() in {"true", "1", "yes"}
WEDDING_AI_PROVIDER = os.getenv("WEDDING_AI_PROVIDER", "ollama")
WEDDING_AI_API_URL = os.getenv("WEDDING_AI_API_URL", "")
WEDDING_AI_API_KEY = os.getenv("WEDDING_AI_API_KEY", "")
WEDDING_AI_API_MODEL = os.getenv("WEDDING_AI_API_MODEL", "")
WEDDING_AI_STRICT_SCHEMA = os.getenv("WEDDING_AI_STRICT_SCHEMA", "false").lower() in {"true", "1", "yes"}
WEDDING_AI_MAX_TOKENS = int(os.getenv("WEDDING_AI_MAX_TOKENS", "2000"))
WEDDING_AI_GUIDED_ANSWERS = os.getenv("WEDDING_AI_GUIDED_ANSWERS", "true").lower() in {"true", "1", "yes"}
WEDDING_CHAT_RATE_LIMIT = 30
