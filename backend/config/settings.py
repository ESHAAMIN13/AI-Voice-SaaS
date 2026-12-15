"""
Django settings for the AI Voice SaaS backend.

Environment-specific values are read from backend/.env (never commit that file).
"""

from datetime import timedelta

from pathlib import Path

import environ
import sys
# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent

# Read environment variables from backend/.env
env = environ.Env(DEBUG=(bool, False))
environ.Env.read_env(BASE_DIR / ".env")

# Secrets and environment-specific settings come from .env, never from code.
SECRET_KEY = env("SECRET_KEY")
DEBUG = env("DEBUG")
ALLOWED_HOSTS = env.list("ALLOWED_HOSTS", default=[])


# Application definition

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",


    # Third-party
    "rest_framework",
    "rest_framework_simplejwt.token_blacklist",
    "corsheaders",
    # Local apps
    "apps.accounts",
    "apps.voices",
    "apps.generations",
    "apps.usage",
    "apps.admin_panel",
]

MIDDLEWARE = [

    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"


# Database
# Database
# Supabase PostgreSQL through the session pooler. The URL comes from .env.

DATABASES = {
    "default": env.db("DATABASE_URL"),
}
DATABASES["default"]["OPTIONS"] = {"sslmode": "require"}


# Password validation

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]


# Internationalization

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True


# Static files

STATIC_URL = "static/"

# Default primary key field type
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"


# Django REST Framework
# Django REST Framework
REST_FRAMEWORK = {
    # All errors use {"success": false, "message": ..., "errors": ...}
    "EXCEPTION_HANDLER": "config.exceptions.custom_exception_handler",
    # JSON only (no browsable HTML API)
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    # Every request is checked for a valid JWT access token
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework_simplejwt.authentication.JWTAuthentication",
    ],
    # Secure by default: an endpoint is private unless it says AllowAny
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    # Rate limits, applied per IP by views that set a throttle_scope
    "DEFAULT_THROTTLE_RATES": {
        "login": "5/min",
        "register": "10/hour",
        "upload": "20/hour",
        "generate": "10/hour",
    },
    "DEFAULT_THROTTLE_CLASSES": ["rest_framework.throttling.ScopedRateThrottle"],
}

# JWT settings (decision J2)
SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=15),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
    # Every refresh gives a new refresh token and the old one is blacklisted,
    # so a stolen refresh token works only once.
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "UPDATE_LAST_LOGIN": True,
    "AUTH_HEADER_TYPES": ("Bearer",),
}

# CORS: only our own frontend may call the API from a browser
CORS_ALLOWED_ORIGINS = env.list("CORS_ALLOWED_ORIGINS", default=[])
# Supabase Storage (backend only; these never go to the frontend)
SUPABASE_URL = env("SUPABASE_URL", default="")
SUPABASE_SERVICE_ROLE_KEY = env("SUPABASE_SERVICE_ROLE_KEY", default="")

# Use our own User model (must be set before the first migration)
AUTH_USER_MODEL = "accounts.User"


# Voice sample validation (Phase 20, decision V5)
VOICE_SAMPLE_MIN_SECONDS = 10
VOICE_SAMPLE_MAX_SECONDS = 60
VOICE_SAMPLE_DURATION_TOLERANCE = 0.5  # browser recordings are rarely exact
VOICE_SAMPLE_MAX_BYTES = 10 * 1024 * 1024
AUDIO_PROBE_TIMEOUT_SECONDS = 20
AUDIO_DECODE_TIMEOUT_SECONDS = 60
FFMPEG_BIN = env("FFMPEG_BIN", default="ffmpeg")
FFPROBE_BIN = env("FFPROBE_BIN", default="ffprobe")

# AI service (Phase 25). The model runs in a separate process, see ai-service/.
AI_SERVICE_URL = env("AI_SERVICE_URL", default="http://127.0.0.1:8001")
AI_SERVICE_TOKEN = env("AI_SERVICE_TOKEN", default="")
AI_SERVICE_TIMEOUT_SECONDS = 600  # CPU generation is slow (about 20x slower than the audio)
TTS_MAX_TEXT_CHARS = 200
TTS_LANGUAGES = ("en", "hi")  # only the languages verified in Phase 24
GENERATION_MAX_ACTIVE_PER_USER = 3  # PENDING + PROCESSING jobs at the same time

# Celery (Phase 27). Redis runs in the "aivoice-redis" container on port 6380.
# Never use 6379 here: that port belongs to another program (Memurai).
CELERY_BROKER_URL = env("CELERY_BROKER_URL", default="redis://127.0.0.1:6380/0")
CELERY_RESULT_BACKEND = env("CELERY_RESULT_BACKEND", default="redis://127.0.0.1:6380/1")
CELERY_ACCEPT_CONTENT = ["json"]
CELERY_TASK_SERIALIZER = "json"
CELERY_RESULT_SERIALIZER = "json"
CELERY_TASK_TRACK_STARTED = True
CELERY_RESULT_EXPIRES = 3600  # results are deleted after 1 hour
CELERY_BROKER_CONNECTION_RETRY_ON_STARTUP = True
# Cache (also used by rate limiting). Redis database 2 on port 6380.
# Tests keep using local memory, so they never touch the real Redis.
if "test" in sys.argv:
    CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
else:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.redis.RedisCache",
            "LOCATION": env("CACHE_URL", default="redis://127.0.0.1:6380/2"),
        }
    }

if "test" in sys.argv:
    # Safety net: a forgotten .delay() in a test must never reach the real Redis
    CELERY_BROKER_URL = "memory://"
    CELERY_RESULT_BACKEND = "cache+memory://"

# Processed sample for the AI model (Phase 21). May change after Phases 23-24.
PROCESSED_SAMPLE_RATE = 24000
PROCESSED_CHANNELS = 1
PROCESSED_TARGET_LUFS = -20  # gentle loudness target, no noise removal

GENERATED_AUDIO_BUCKET = "generated-audio"
GENERATION_RETRY_MAX = 3  # only when the AI service says "busy"
GENERATION_RETRY_DELAY_SECONDS = 30
GENERATION_STUCK_MINUTES = 15  # older PROCESSING jobs are treated as dead
# httpx logs full URLs at INFO level, and signed storage URLs contain a token.
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "loggers": {
        "httpx": {"level": "WARNING"},
        "httpcore": {"level": "WARNING"},
    },
}

# Generated audio (Phase 30): stored as 16-bit mono WAV, same size limit as the bucket
GENERATED_AUDIO_SAMPLE_RATE = 24000
GENERATED_AUDIO_MAX_BYTES = 20 * 1024 * 1024

GENERATION_HISTORY_PAGE_SIZE = 20  # fixed on the server, the client cannot change it

GENERATION_AUDIO_URL_SECONDS = 300  # playback link lifetime (PL-3)
REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]["audio_url"] = "120/hour"  # PL-5

REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]["download_url"] = "60/hour"  # DL-3

# Weekly credits (Phase 35)
CREDIT_WEEK_UTC_OFFSET_HOURS = 5  # the week starts Monday 00:00 Pakistan time (UTC+5)
CREDITS_PER_BLOCK = 50
CREDIT_BLOCK_SECONDS = 30
ESTIMATED_SECONDS_PER_CHAR = 0.15  # a first guess from ONE measurement, tune it later
DEFAULT_PLANS = {"free": ("Free", 200), "pro": ("Pro", 500)}  # slug: (name, weekly credits)
WAITING_GENERATIONS_MAX = 5
