"""Django settings for boondock_proj. All secrets and environment-specific values come from env vars."""

import os
import warnings
from datetime import timedelta
from pathlib import Path
from urllib.parse import urlsplit

from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent


def env_bool(name, default=False):
    return os.environ.get(name, str(default)).strip().lower() in ("1", "true", "yes", "on")


def env_list(name, default=""):
    return [item.strip() for item in os.environ.get(name, default).split(",") if item.strip()]


# --- Core -------------------------------------------------------------------
SECRET_KEY = os.environ["DJANGO_SECRET_KEY"]  # fail fast if missing
DEBUG = env_bool("DEBUG", False)  # safe default for production
ALLOWED_HOSTS = env_list("ALLOWED_HOSTS")
FRONTEND_ORIGINS = env_list("FRONTEND_ORIGINS", "http://localhost,http://localhost:5173")
APP_USER_AGENT = os.environ.get("APP_USER_AGENT", "BoondockBase/1.0")
if not DEBUG and "APP_USER_AGENT" not in os.environ:
    # Nominatim's usage policy wants an identifying User-Agent with contact info. Set it via env.
    warnings.warn("APP_USER_AGENT is not set; set it to 'AppName/1.0 (contact)' in production")
# Public Overpass servers are volunteer-run and often busy, so we try several, in this order.
OVERPASS_URLS = env_list(
    "OVERPASS_URLS",
    "https://overpass-api.de/api/interpreter,"
    "https://overpass.kumi.systems/api/interpreter,"
    "https://overpass.private.coffee/api/interpreter",
)
# The server POSTs to these, so a bad value is a server-side request forgery risk: fail fast.
# Plain http (for a local test double) is only accepted when DEBUG is on; no embedded credentials.
for _url in OVERPASS_URLS:
    _parts = urlsplit(_url)
    if (
        _parts.scheme not in (("http", "https") if DEBUG else ("https",))
        or not _parts.hostname
        or _parts.username
        or _parts.password
    ):
        raise ImproperlyConfigured(
            "OVERPASS_URLS entries must be https URLs with a hostname (http only when DEBUG is on)"
        )



INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # Third party
    "rest_framework",
    "rest_framework_simplejwt.token_blacklist",
    "corsheaders",
    # Local
    "users",
    "basecamps",
    "loadouts",
    "scout",
]

AUTH_USER_MODEL = "users.User"

MIDDLEWARE = [
    "corsheaders.middleware.CorsMiddleware",  # must be above CommonMiddleware
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "boondock_proj.urls"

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

WSGI_APPLICATION = "boondock_proj.wsgi.application"

# --- Database (PostgreSQL via psycopg 3) -------------------------------------
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.environ["POSTGRES_DB"],
        "USER": os.environ["POSTGRES_USER"],
        "PASSWORD": os.environ["POSTGRES_PASSWORD"],
        "HOST": os.environ.get("POSTGRES_HOST", "db"),
        "PORT": os.environ.get("POSTGRES_PORT", "5432"),
    }
}

# --- Cache (Redis) -----------------------------------------------------------
CACHES = {
    "default": {
        "BACKEND": "django_redis.cache.RedisCache",
        "LOCATION": os.environ["REDIS_URL"],
        "OPTIONS": {
            "CLIENT_CLASS": "django_redis.client.DefaultClient",
            # JSON, not the default pickle: a poisoned cache entry can't become code execution.
            "SERIALIZER": "django_redis.serializers.json.JSONSerializer",
        },
    }
}

# --- Passwords ---------------------------------------------------------------
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# --- Django REST Framework + JWT in HttpOnly cookies --------------------------
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["users.authentication.CookieJWTAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_THROTTLE_RATES": {
        "login": "5/min",  # per client IP
        "login_identifier": "10/hour",  # per email/username being guessed, from any IP
        "register": "10/hour",
        "refresh": "30/min",
        "profile": "30/min",
        "scout": "30/min",  # land-check, per user; protects the free third-party APIs we proxy
        "scout_locate": "10/min",  # locate fans out to up to 3 upstream calls
        "scout_conditions": "60/min",  # a cache miss is a live Open-Meteo call; the client caches per location
        "scout_discover": "6/min",  # one search can fan out to geocoding, Overpass, elevation and up to 30 land checks
        "basecamp_write": "20/min",  # create/update can trigger the same upstream lookups
        "loadout_write": "120/min",  # no outside APIs here; high enough for fast check-off, low enough to stop abuse
    },
    # Nginx is the single trusted proxy; use the client IP it appends to X-Forwarded-For.
    "NUM_PROXIES": 1,
}

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=15),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
}

AUTH_COOKIE_ACCESS = "boondock_access"
AUTH_COOKIE_REFRESH = "boondock_refresh"
AUTH_COOKIE_SECURE = not DEBUG  # HTTPS-only cookies in production
AUTH_COOKIE_SAMESITE = "Lax"

# --- CORS / CSRF --------------------------------------------------------------
CORS_ALLOWED_ORIGINS = FRONTEND_ORIGINS
CORS_ALLOW_CREDENTIALS = True
CSRF_TRUSTED_ORIGINS = FRONTEND_ORIGINS

# --- Internationalization & static ---------------------------------------------
LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"