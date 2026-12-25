import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def env_bool(name, default=False):
    return os.environ.get(name, str(default)).lower() in ("1", "true", "yes", "on")


SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "dev-only-insecure-key-change-in-production")
DEBUG = env_bool("DJANGO_DEBUG", True)
ALLOWED_HOSTS = [h for h in os.environ.get("DJANGO_ALLOWED_HOSTS", "*").split(",") if h]
CSRF_TRUSTED_ORIGINS = [o for o in os.environ.get("CSRF_TRUSTED_ORIGINS", "").split(",") if o]
if DEBUG:
    CSRF_TRUSTED_ORIGINS += ["http://127.0.0.1:8009", "http://localhost:8009"]

# Behind an HTTPS tunnel or reverse proxy the request reaches Django over plain
# HTTP. Without this, Django thinks the page is insecure, the browser's
# https:// Origin does not match, and every form (register, login, cart, chat)
# fails with 403 CSRF verification failed.
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
if DEBUG:
    # Public demo tunnels used for client previews (temporary links).
    CSRF_TRUSTED_ORIGINS += [
        "https://*.trycloudflare.com",
        "https://*.lhr.life",
        "https://*.localhost.run",
        "https://*.serveo.net",
        "https://*.serveousercontent.com",
        "https://*.loca.lt",
        "https://*.ngrok-free.app",
    ]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "accounts",
    "academy",
    "training",
    "schedule",
    "shop",
    "content",
    "chat",
    "twin",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "accounts.middleware.LastSeenMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [BASE_DIR / "templates"],
    "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.request",
        "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages",
        "config.seo.seo_meta",
        "accounts.context.notifications",
        "content.context.app_info",
    ]},
}]

WSGI_APPLICATION = "config.wsgi.application"

DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": BASE_DIR / "db.sqlite3"}}

AUTH_USER_MODEL = "accounts.User"
AUTH_PASSWORD_VALIDATORS = []

LANGUAGE_CODE = "fa"
TIME_ZONE = "Asia/Tehran"
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"

# Athlete photos for the digital twin (face and full body).
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "dashboard"
LOGOUT_REDIRECT_URL = "home"

# ---------------------------------------------------------------------------
# AI: local LLM (Ollama) + RAG over the site's own content. Zero API cost:
# the model runs on the same machine and retrieval is a pure-Python index, so
# no external key, no per-call price. Swap OLLAMA_URL for a hosted endpoint if
# you ever want a cloud model; the code path is identical.
# ---------------------------------------------------------------------------
AI_ENABLED = env_bool("AI_ENABLED", True)

# SMS for the phone confirmation at sign-up. Local default prints the code to
# the server console; point SMS_URL/SMS_API_KEY at a provider for real texts.
SMS_PROVIDER = os.environ.get("SMS_PROVIDER", "console")
SMS_URL = os.environ.get("SMS_URL", "")
SMS_API_KEY = os.environ.get("SMS_API_KEY", "")

# Provider 1 — local Ollama (truly zero cost, runs on this machine).
# Provider 2 — any OpenAI-compatible endpoint with a free tier (Groq, OpenRouter,
# Google Gemini, …): set LLM_PROVIDER=openai plus the three values below.
LLM_PROVIDER = os.environ.get("LLM_PROVIDER", "ollama")          # "ollama" | "openai"
OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434")
OLLAMA_MODEL = os.environ.get("OLLAMA_MODEL", "qwen2.5:7b")
LLM_BASE_URL = os.environ.get("LLM_BASE_URL", "")
LLM_MODEL = os.environ.get("LLM_MODEL", "")
LLM_API_KEY = os.environ.get("LLM_API_KEY", "")

# Keep the chat snappy: if the model is slower than this, the RAG extractive
# answer is returned instead, so the widget never hangs.
AI_TIMEOUT = int(os.environ.get("AI_TIMEOUT", "120"))
AI_CHAT_TIMEOUT = int(os.environ.get("AI_CHAT_TIMEOUT", "60"))
# خلاصه و ترجمهٔ خودکار مقاله‌ها و اخبار با مدل محلی (ثانیه)
AI_ENRICH_TIMEOUT = int(os.environ.get("AI_ENRICH_TIMEOUT", "300"))
AI_RAG_TOPK = int(os.environ.get("AI_RAG_TOPK", "4"))

# ---- Messaging integrations (stay off until a token is set) ----
TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_BOT_USERNAME = os.environ.get("TELEGRAM_BOT_USERNAME", "")
WHATSAPP_TOKEN = os.environ.get("WHATSAPP_TOKEN", "")
WHATSAPP_PHONE_ID = os.environ.get("WHATSAPP_PHONE_ID", "")
WHATSAPP_NUMBER = os.environ.get("WHATSAPP_NUMBER", "")
SITE_BASE_URL = os.environ.get("SITE_BASE_URL", "http://127.0.0.1:8009")
