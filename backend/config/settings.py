"""Settings. Every credential and environment-specific value comes from an environment variable."""
import os
from pathlib import Path
from urllib.parse import parse_qsl, unquote, urlsplit

from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent

_dotenv = BASE_DIR / ".env"
if _dotenv.exists():  # local development only; Render provides real environment variables
    for _line in _dotenv.read_text().splitlines():
        if "=" in _line and not _line.lstrip().startswith("#"):
            _key, _value = _line.split("=", 1)
            os.environ.setdefault(_key.strip(), _value.strip().strip("'\""))


def env(name, default=None):
    value = os.environ.get(name, default)
    if value is None:
        raise ImproperlyConfigured(f"Set the {name} environment variable")
    return value


def env_bool(name, default=False):
    return env(name, str(default)).lower() in ("1", "true", "yes")


def env_list(name, default=""):
    return [item.strip() for item in env(name, default).split(",") if item.strip()]


DEBUG = env_bool("DJANGO_DEBUG")
SECRET_KEY = env("DJANGO_SECRET_KEY")
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1")
if os.environ.get("RENDER_EXTERNAL_HOSTNAME"):
    ALLOWED_HOSTS.append(os.environ["RENDER_EXTERNAL_HOSTNAME"])

INSTALLED_APPS = [
    "django.contrib.postgres",
    "django.contrib.staticfiles",
    "corsheaders",
    "rest_framework",
    "drf_spectacular",
    "common",
    "accounts",
    "customers",
    "products",
    "inventory",
    "orders",
    "production",
    "transactions",
    "virtual_tryon",
    "color_recommendations",
    "reports",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "common.middleware.RequestLogMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
TEMPLATES = [{"BACKEND": "django.template.backends.django.DjangoTemplates", "APP_DIRS": True}]
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

# --- Database: Supabase PostgreSQL. The schema lives in supabase/migrations, so models are unmanaged. ---
_db = urlsplit(env("DATABASE_URL"))
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": _db.path.lstrip("/"),
        "USER": unquote(_db.username or ""),
        "PASSWORD": unquote(_db.password or ""),
        "HOST": _db.hostname,
        "PORT": _db.port or 5432,
        "OPTIONS": dict(parse_qsl(_db.query)),
        "CONN_MAX_AGE": 60,
        "CONN_HEALTH_CHECKS": True,
        # Safe behind Supabase's connection pooler
        "DISABLE_SERVER_SIDE_CURSORS": True,
    }
}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
USE_TZ = True
TIME_ZONE = env("BUSINESS_TIME_ZONE", "Asia/Manila")  # decides where a business day starts and ends in reports

CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
if os.environ.get("REDIS_URL"):  # needed for exact rate limits when more than one process serves the API
    CACHES["default"] = {"BACKEND": "django.core.cache.backends.redis.RedisCache", "LOCATION": env("REDIS_URL")}

# --- Supabase ---
SUPABASE_URL = env("SUPABASE_URL").rstrip("/")
SUPABASE_SECRET_KEY = env("SUPABASE_SECRET_KEY")  # server only: never send to the browser
SUPABASE_JWT_ISSUER = env("SUPABASE_JWT_ISSUER", f"{SUPABASE_URL}/auth/v1")
FRONTEND_URL = env("FRONTEND_URL", "http://localhost:3000").rstrip("/")

# --- API ---
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["accounts.authentication.SupabaseAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["common.permissions.DeclaredAccess"],
    "DEFAULT_RENDERER_CLASSES": ["common.api.EnvelopeRenderer"],
    "DEFAULT_PARSER_CLASSES": [
        "rest_framework.parsers.JSONParser",
        "rest_framework.parsers.MultiPartParser",
    ],
    "DEFAULT_PAGINATION_CLASS": "common.api.Pagination",
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_THROTTLE_CLASSES": [
        "common.throttling.AnonThrottle",
        "common.throttling.UserThrottle",
        "common.throttling.ScopedThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {
        "anon": env("THROTTLE_ANON", "120/min"),
        "user": env("THROTTLE_USER", "300/min"),
        "upload": env("THROTTLE_UPLOAD", "30/min"),
        "ai": env("THROTTLE_AI", "10/min"),
        "export": env("THROTTLE_EXPORT", "20/min"),
    },
    "NUM_PROXIES": int(env("NUM_PROXIES", "1")),
    "EXCEPTION_HANDLER": "common.api.exception_handler",
    "UNAUTHENTICATED_USER": None,
    "COERCE_DECIMAL_TO_STRING": True,
    "TEST_REQUEST_DEFAULT_FORMAT": "json",
}
SPECTACULAR_SETTINGS = {
    "TITLE": "Apparel Management System API",
    "DESCRIPTION": "Sign in with Supabase Auth and send the access token as `Authorization: Bearer <token>`.\n\n"
    'Responses are `{"success": true, "data": ..., "meta": ...}` or '
    '`{"success": false, "error": {"code", "message", "details"}}`.',
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "SERVE_PERMISSIONS": ["common.permissions.PublicAccess"],
    "SERVE_AUTHENTICATION": [],
}

# --- Security ---
CORS_ALLOWED_ORIGINS = env_list("CORS_ALLOWED_ORIGINS", FRONTEND_URL)
CORS_EXPOSE_HEADERS = ["Content-Disposition", "Retry-After"]  # download names, and when to try again
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = env_bool("SECURE_SSL_REDIRECT", not DEBUG)
SECURE_REDIRECT_EXEMPT = [r"^api/v1/health$"]
SECURE_HSTS_SECONDS = 0 if DEBUG else 31536000
SECURE_CONTENT_TYPE_NOSNIFF = True
APPEND_SLASH = False
MAX_IMAGE_BYTES = 10 * 1024 * 1024
DATA_UPLOAD_MAX_MEMORY_SIZE = 2 * 1024 * 1024  # non-file part of a request
FILE_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"line": {"format": "%(asctime)s %(levelname)s %(name)s %(message)s"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "line"}},
    "root": {"handlers": ["console"], "level": env("LOG_LEVEL", "INFO")},
    "loggers": {"httpx": {"level": "WARNING"}},  # httpx logs URLs, which can hold signed tokens
}

# --- Virtual try-on: the CatVTON GPU service in inference/. Without a URL the feature reports itself as unavailable. ---
TRYON_API_URL = env("TRYON_API_URL", "").rstrip("/")
TRYON_API_TOKEN = env("TRYON_API_TOKEN", "")
TRYON_TIMEOUT_SECONDS = int(env("TRYON_TIMEOUT_SECONDS", "900"))  # includes the wait for a GPU and the first model load
TRYON_STEPS = int(env("TRYON_STEPS", "50"))
TRYON_GUIDANCE = float(env("TRYON_GUIDANCE", "2.5"))
TRYON_BACKGROUND = env_bool("TRYON_BACKGROUND", True)  # follow jobs in a thread, so results arrive with the browser closed

# --- OpenAI: optional written styling advice. It never receives photos and never makes images. ---
OPENAI_API_KEY = env("OPENAI_API_KEY", "")
OPENAI_MODEL = env("OPENAI_MODEL", "")
