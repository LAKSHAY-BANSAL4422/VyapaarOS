import os
from urllib.parse import parse_qs, unquote, urlsplit

# Local Compose configuration with optional cloud environment overrides.
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "local-development-only-django-key")
DEBUG = False
PUBLIC_ORIGIN = os.environ.get("PUBLIC_ORIGIN", "").strip().rstrip("/")
_extra_hosts = [h.strip() for h in os.environ.get("ALLOWED_HOSTS", "").split(",") if h.strip()]
if PUBLIC_ORIGIN:
    _parsed_origin = urlsplit(PUBLIC_ORIGIN)
    if _parsed_origin.hostname:
        _extra_hosts.append(_parsed_origin.hostname)
ALLOWED_HOSTS = list(dict.fromkeys(["localhost", "127.0.0.1", "api", "testserver", *_extra_hosts]))
CSRF_TRUSTED_ORIGINS = [
    f"http://{host}:{os.getenv('WEB_PORT', '3000')}" for host in ("localhost", "127.0.0.1")
]
if PUBLIC_ORIGIN:
    CSRF_TRUSTED_ORIGINS.append(PUBLIC_ORIGIN)
if PUBLIC_ORIGIN.startswith("https://"):
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

ROOT_URLCONF = "config.urls"
INSTALLED_APPS = ["django.contrib.auth", "django.contrib.contenttypes", "django.contrib.sessions",
                  "rest_framework", "business"]
MIDDLEWARE = ["django.middleware.security.SecurityMiddleware", "django.contrib.sessions.middleware.SessionMiddleware",
              "django.middleware.common.CommonMiddleware", "django.middleware.csrf.CsrfViewMiddleware",
              "django.contrib.auth.middleware.AuthenticationMiddleware"]

_db_url = os.environ.get("DATABASE_URL", "").strip()
if _db_url:
    _u = urlsplit(_db_url)
    _q = parse_qs(_u.query)
    _db_opts = {"sslmode": _q["sslmode"][0]} if "sslmode" in _q else {}
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": _u.path.lstrip("/"),
            "USER": unquote(_u.username or ""),
            "PASSWORD": unquote(_u.password or ""),
            "HOST": _u.hostname or "localhost",
            "PORT": str(_u.port or 5432),
            "OPTIONS": _db_opts,
        }
    }
else:
    DATABASES = {"default": {"ENGINE": "django.db.backends.postgresql", "HOST": "db",
                             "NAME": os.environ["POSTGRES_DB"], "USER": os.environ["POSTGRES_USER"],
                             "PASSWORD": os.environ["POSTGRES_PASSWORD"]}}
AUTH_PASSWORD_VALIDATORS = [{"NAME": f"django.contrib.auth.password_validation.{name}"}
    for name in ["UserAttributeSimilarityValidator", "MinimumLengthValidator",
                 "CommonPasswordValidator", "NumericPasswordValidator"]]
REST_FRAMEWORK = {"DEFAULT_AUTHENTICATION_CLASSES": ["rest_framework.authentication.SessionAuthentication"],
                  "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
                  "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"]}
ASGI_APPLICATION = "config.asgi.application"
REDIS_URL = os.environ.get("REDIS_URL", "redis://redis:6379/0").strip()
CHANNEL_LAYERS = {"default": {"BACKEND": "channels_redis.core.RedisChannelLayer", "CONFIG": {"hosts": [REDIS_URL]}}}
CELERY_BROKER_URL = REDIS_URL
CELERY_BEAT_SCHEDULE = {"refresh-business-alerts": {"task":"business.tasks.refresh_business_alerts", "schedule":3600.0}}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
TIME_ZONE = "Asia/Kolkata"
USE_TZ = True
EMAIL_BACKEND = "django.core.mail.backends.filebased.EmailBackend"
EMAIL_FILE_PATH = "/tmp/vyapaaros-mail"
DEFAULT_FROM_EMAIL = "accounts@vyapaaros.test"
WEB_ORIGIN = PUBLIC_ORIGIN or f"http://127.0.0.1:{os.getenv('WEB_PORT', '3000')}"
