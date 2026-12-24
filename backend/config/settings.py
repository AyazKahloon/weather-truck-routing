"""Django settings, read from environment variables (and backend/.env when present)."""

from pathlib import Path

import environ
from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent

env = environ.Env(
    DJANGO_DEBUG=(bool, False),
    ALLOWED_HOSTS=(list, ["localhost", "127.0.0.1"]),
    CORS_ALLOWED_ORIGINS=(list, ["http://localhost:5173"]),
    STADIA_MAPS_API_KEY=(str, ""),
    ROUTING_DAILY_CAP=(int, 300),
    GEOCODE_DAILY_CAP=(int, 2000),
    EMPTY_TRUCK_LB=(int, 35000),
    UPSTASH_REDIS_URL=(str, ""),
    OPEN_METEO_BASE_URL=(str, "https://api.open-meteo.com/v1"),
    LOG_LEVEL=(str, "INFO"),
    NUM_PROXIES=(int, None),
)
environ.Env.read_env(BASE_DIR / ".env", parse_comments=True)

SECRET_KEY = env("DJANGO_SECRET_KEY")
DEBUG = env("DJANGO_DEBUG")
ALLOWED_HOSTS = env("ALLOWED_HOSTS")

INSTALLED_APPS = [
    "django.contrib.staticfiles",
    "corsheaders",
    "rest_framework",
    "drf_spectacular",
]

MIDDLEWARE = [
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    # Plan and heatmap JSON compress ~10x; this matters for a smooth first render.
    "django.middleware.gzip.GZipMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
# The only entrypoint: Vercel serves ASGI_APPLICATION instead when it is set, and our sync views
# run one at a time under ASGI (DECISIONS B26), so it is deliberately left out.
WSGI_APPLICATION = "config.wsgi.application"

# The app is stateless: plans live in the cache, so no database is configured.
DATABASES: dict[str, dict[str, str]] = {}

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "APP_DIRS": True,
        "OPTIONS": {"context_processors": []},
    }
]

STATIC_URL = "static/"
USE_TZ = True
TIME_ZONE = "UTC"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

CORS_ALLOWED_ORIGINS = env("CORS_ALLOWED_ORIGINS")

# Production (DEBUG off): the host terminates TLS and forwards the original scheme. No redirect
# to HTTPS here, because the host's internal health check calls the app over plain HTTP.
if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_HSTS_SECONDS = 60 * 60 * 24 * 365
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_CONTENT_TYPE_NOSNIFF = True
    SECURE_REFERRER_POLICY = "same-origin"

# `manage.py check --deploy` warnings that do not apply to this API:
SILENCED_SYSTEM_CHECKS = [
    "security.W003",  # CSRF: no cookies or sessions; every endpoint is anonymous JSON.
    "security.W008",  # HTTPS redirect: the host's edge forces HTTPS; its health check uses HTTP.
    "security.W021",  # HSTS preload: needs a domain we own, not a shared *.vercel.app one.
]

UPSTASH_REDIS_URL = env("UPSTASH_REDIS_URL")
# On Vercel each request may land on a different short-lived instance, so plans (looked up again
# by the heatmap), quotas and rate limits must live in Redis. Fail at start-up, not at random.
if env.bool("VERCEL", default=False) and not UPSTASH_REDIS_URL:
    raise ImproperlyConfigured("UPSTASH_REDIS_URL is required on Vercel (shared cache).")
if UPSTASH_REDIS_URL:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.redis.RedisCache",
            "LOCATION": UPSTASH_REDIS_URL,
        }
    }
else:
    # LocMemCache keeps only 300 entries by default, but one cross-country plan and its
    # heatmap store ~550 weather cells, so the default would evict a trip's cache at once.
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "OPTIONS": {"MAX_ENTRIES": 20_000},
        }
    }

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [],
    "DEFAULT_PERMISSION_CLASSES": [],
    "UNAUTHENTICATED_USER": None,
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
    "EXCEPTION_HANDLER": "truckroute.api.exceptions.api_exception_handler",
    "DEFAULT_THROTTLE_RATES": {"plan": "20/hour", "suggest": "120/hour"},
    # Behind the host's proxy the client IP is the last X-Forwarded-For hop it added.
    "NUM_PROXIES": env("NUM_PROXIES"),
}

SPECTACULAR_SETTINGS = {
    "TITLE": "Weather-Aware Truck Routing API",
    "VERSION": "0.1.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "ENUM_NAME_OVERRIDES": {"DecidingCriterionEnum": "truckroute.api.serializers.CRITERIA"},
}

STADIA_MAPS_API_KEY = env("STADIA_MAPS_API_KEY")
ROUTING_DAILY_CAP = env("ROUTING_DAILY_CAP")
GEOCODE_DAILY_CAP = env("GEOCODE_DAILY_CAP")
EMPTY_TRUCK_LB = env("EMPTY_TRUCK_LB")
OPEN_METEO_BASE_URL = env("OPEN_METEO_BASE_URL")

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"plain": {"format": "%(asctime)s %(levelname)s %(name)s %(message)s"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "plain"}},
    "root": {"handlers": ["console"], "level": env("LOG_LEVEL")},
    # httpx logs every request URL at INFO, and Stadia's key is a query parameter.
    "loggers": {
        "httpx": {"level": "WARNING"},
        "httpcore": {"level": "WARNING"},
    },
}
