import os

# Local Compose configuration. Production settings require separate deployment review.
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "local-development-only-django-key")
DEBUG = False
ALLOWED_HOSTS = ["localhost", "127.0.0.1", "api", "testserver"]
CSRF_TRUSTED_ORIGINS = [
    f"http://{host}:{os.getenv('WEB_PORT', '3000')}" for host in ("localhost", "127.0.0.1")
]
ROOT_URLCONF = "config.urls"
INSTALLED_APPS = ["django.contrib.auth", "django.contrib.contenttypes", "django.contrib.sessions",
                  "rest_framework", "business"]
MIDDLEWARE = ["django.middleware.security.SecurityMiddleware", "django.contrib.sessions.middleware.SessionMiddleware",
              "django.middleware.common.CommonMiddleware", "django.middleware.csrf.CsrfViewMiddleware",
              "django.contrib.auth.middleware.AuthenticationMiddleware"]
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
REDIS_URL = os.environ["REDIS_URL"]
CHANNEL_LAYERS = {"default": {"BACKEND": "channels_redis.core.RedisChannelLayer", "CONFIG": {"hosts": [REDIS_URL]}}}
CELERY_BROKER_URL = REDIS_URL
CELERY_BEAT_SCHEDULE = {"refresh-business-alerts": {"task":"business.tasks.refresh_business_alerts", "schedule":3600.0}}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
TIME_ZONE = "Asia/Kolkata"
USE_TZ = True
EMAIL_BACKEND = "django.core.mail.backends.filebased.EmailBackend"
EMAIL_FILE_PATH = "/tmp/vyapaaros-mail"
DEFAULT_FROM_EMAIL = "accounts@vyapaaros.test"
WEB_ORIGIN = f"http://127.0.0.1:{os.getenv('WEB_PORT', '3000')}"
