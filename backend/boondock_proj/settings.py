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
    "https://overpass.openstreetmap.fr/api/interpreter,"
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter,"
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
    "pins",
    "scout",
    "drf_spectacular",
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
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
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
        "scout_suggest": "90/min",  # type-ahead place suggestions; results are cached for 6 hours
        "scout_conditions": "60/min",  # a cache miss is a live Open-Meteo call; the client caches per location
        "scout_discover": "6/min",  # one search can fan out to geocoding, Overpass, elevation and up to 30 land checks
        "basecamp_write": "20/min",  # create/update can trigger the same upstream lookups
        "loadout_write": "120/min",  # no outside APIs here; high enough for fast check-off, low enough to stop abuse
        "avatar_write": "10/min",  # re-encoding an image is CPU work: keep uploads slow
        "pin_write": "60/min",  # map pins: no outside APIs, but cap abuse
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

# --- Logging ---------------------------------------------------------------------------------
LOG_LEVEL = os.environ.get("LOG_LEVEL", "DEBUG" if DEBUG else "INFO").upper()
if LOG_LEVEL not in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}:
    raise ImproperlyConfigured("LOG_LEVEL must be DEBUG, INFO, WARNING, ERROR or CRITICAL")

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "standard": {"format": "%(asctime)s %(levelname)s %(name)s: %(message)s"},
    },
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "standard"},  # Docker collects stdout
    },
    "root": {"handlers": ["console"], "level": LOG_LEVEL},
    "loggers": {
        "django.request": {"level": "WARNING"},  # one line per 4xx/5xx
        "django.security": {"level": "WARNING"},
    },
}

# --- Production security (only when DEBUG is off) ---------------------------------------------
if not DEBUG:
    # Refuse to start with a configuration that is obviously unsafe, instead of failing quietly.
    if len(SECRET_KEY) < 50 or SECRET_KEY.startswith("django-insecure"):
        raise ImproperlyConfigured("DJANGO_SECRET_KEY must be a long random value in production")
    if not ALLOWED_HOSTS:
        raise ImproperlyConfigured("ALLOWED_HOSTS must be set in production")
    if any(not origin.startswith("https://") for origin in FRONTEND_ORIGINS):
        raise ImproperlyConfigured("FRONTEND_ORIGINS must all be https:// origins in production")

    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")  # Nginx terminates TLS and sets this
    SECURE_SSL_REDIRECT = env_bool("SECURE_SSL_REDIRECT", True)
    SECURE_REDIRECT_EXEMPT = [r"^api/health/$"]  # load-balancer health checks arrive over plain HTTP
    SECURE_HSTS_SECONDS = int(os.environ.get("SECURE_HSTS_SECONDS", 60 * 60 * 24 * 30))  # start at 30 days
    SECURE_HSTS_INCLUDE_SUBDOMAINS = env_bool("SECURE_HSTS_INCLUDE_SUBDOMAINS", False)
    SECURE_HSTS_PRELOAD = False
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_CONTENT_TYPE_NOSNIFF = True
    SECURE_REFERRER_POLICY = "same-origin"
    X_FRAME_OPTIONS = "DENY"

SPECTACULAR_SETTINGS = {
    "TITLE": "BoondockBase API",
    "DESCRIPTION": (
        "Off-grid camping: basecamps, gear loadouts and Scout (land status, weather, discovery). "
        "Authentication is an HttpOnly JWT cookie; unsafe requests also need an X-CSRFToken header."
    ),
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
}

# --- Uploaded files (profile photos) -------------------------------------------------------------
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"  # a Docker volume in compose; Nginx serves it read-only
FILE_UPLOAD_MAX_MEMORY_SIZE = 2_621_440  # uploads above 2.5 MB spool to a temp file instead of RAM
AVATAR_MAX_UPLOAD_BYTES = 5 * 1024 * 1024  # Nginx allows 6 MB so this message, not a bare 413, is what users see
