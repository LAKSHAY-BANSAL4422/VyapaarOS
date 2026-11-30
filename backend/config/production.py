"""Release settings for a TLS-terminating reverse proxy on the same trusted host."""
import os
from urllib.parse import urlsplit
from django.core.exceptions import ImproperlyConfigured

from .settings import *

SECRET_KEY = os.environ["DJANGO_SECRET_KEY"]
WEB_ORIGIN = os.environ["PUBLIC_ORIGIN"].rstrip("/")
origin = urlsplit(WEB_ORIGIN)
if len(SECRET_KEY)<50 or origin.scheme!="https" or not origin.hostname or origin.path or origin.query or origin.fragment:
    raise ImproperlyConfigured("Supply a random Django secret of at least 50 characters and an HTTPS origin.")
ALLOWED_HOSTS = [origin.hostname,"api","localhost","127.0.0.1"]
CSRF_TRUSTED_ORIGINS = [WEB_ORIGIN]
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
SESSION_COOKIE_HTTPONLY = True
EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
EMAIL_HOST = os.environ["SMTP_HOST"]
EMAIL_PORT = int(os.getenv("SMTP_PORT","587"))
EMAIL_USE_TLS = True
EMAIL_HOST_USER = os.environ["SMTP_USER"]
EMAIL_HOST_PASSWORD = os.environ["SMTP_PASSWORD"]
EMAIL_TIMEOUT = 10
DEFAULT_FROM_EMAIL = os.environ["MAIL_FROM"]
