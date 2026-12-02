import os
import secrets
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
DATA = Path(os.environ.get("PURU_DATA", BASE.parent / ".again-data")).resolve()
DATA.mkdir(mode=0o700, parents=True, exist_ok=True)
key = DATA / "session.key"
if not key.exists():
    try:
        with os.fdopen(os.open(key, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
            f.write(secrets.token_hex(48))
    except FileExistsError:
        pass
SECRET_KEY = key.read_text().strip()
DEBUG = False
ALLOWED_HOSTS = os.environ.get("PURU_HOSTS", "localhost,127.0.0.1,[::1]").split(",")
ROOT_URLCONF = "puru.urls"
INSTALLED_APPS = [
    "django.contrib.admin", "django.contrib.auth", "django.contrib.contenttypes",
    "django.contrib.sessions", "django.contrib.messages", "django.contrib.staticfiles", "puru",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware", "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware", "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware", "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
TEMPLATES = [{"BACKEND": "django.template.backends.django.DjangoTemplates", "APP_DIRS": True, "DIRS": [BASE / "puru" / "templates"],
              "OPTIONS": {"context_processors": ["django.template.context_processors.request",
                  "django.contrib.auth.context_processors.auth", "django.contrib.messages.context_processors.messages"]}}]
DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": DATA / "site.sqlite3",
                          "OPTIONS": {"timeout": 15, "transaction_mode": "IMMEDIATE"}}}
TIME_ZONE = "Pacific/Auckland"
USE_TZ = True
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
STATIC_URL = "/static/"
MEDIA_ROOT = DATA / "media"
LOGIN_URL = "/login/"
LOGIN_REDIRECT_URL = "/my/plans/"
LOGOUT_REDIRECT_URL = "/"
SESSION_COOKIE_NAME = "puru_session"
CSRF_COOKIE_NAME = "puru_csrf"
SECURE_REFERRER_POLICY = "same-origin"
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
]

# A phone scanning a code shown on a desktop needs the phone-facing origin.
origin_file = DATA / "public-origin.txt"
PURU_PUBLIC_ORIGIN = os.environ.get("PURU_PUBLIC_ORIGIN", origin_file.read_text().strip() if origin_file.exists() else "").rstrip("/")
