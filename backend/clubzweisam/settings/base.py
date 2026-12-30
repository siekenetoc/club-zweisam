import os
import subprocess
from pathlib import Path

import dj_database_url
from django.core.exceptions import ImproperlyConfigured
from django.utils import timezone
from django.utils.dateparse import parse_datetime


def _load_dotenv(path: Path) -> None:
    if not path.is_file():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def env(name: str, default: str | None = None) -> str | None:
    return os.environ.get(name, default)


def env_bool(name: str, default: bool = False) -> bool:
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def env_list(name: str, default: str = "") -> list[str]:
    value = os.environ.get(name, default)
    return [item.strip() for item in value.split(",") if item.strip()]


BASE_DIR = Path(__file__).resolve().parents[2]
PROJECT_ROOT = BASE_DIR.parent

_load_dotenv(PROJECT_ROOT / ".env")

SECRET_KEY = env("SECRET_KEY", "dev-insecure-secret-key-change-me")
if not SECRET_KEY:
    raise ImproperlyConfigured("SECRET_KEY ist nicht gesetzt.")

DEBUG = env_bool("DEBUG", False)


def _version_file() -> str:
    try:
        return (BASE_DIR / "VERSION").read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def _git_commit() -> str:
    env_commit = (env("GIT_COMMIT") or "").strip()
    if env_commit and env_commit.lower() != "unknown":
        return env_commit
    for cwd in (BASE_DIR, PROJECT_ROOT):
        try:
            result = subprocess.run(
                ["git", "-c", "safe.directory=*", "rev-parse", "--short", "HEAD"],
                cwd=cwd,
                check=True,
                capture_output=True,
                text=True,
                timeout=3,
            )
        except (OSError, subprocess.SubprocessError):
            continue
        commit = result.stdout.strip()
        if commit:
            return commit
    return "unknown"


APP_VERSION = (env("APP_VERSION") or _version_file() or "0.0.0").strip()
GIT_COMMIT = _git_commit()
SITE_ENV = (env("SITE_ENV") or ("dev" if DEBUG else "prod")).strip()

REGISTRATION_ENABLED = env_bool("REGISTRATION_ENABLED", True)
_launch_at_raw = (env("PLATFORM_LAUNCH_AT") or "").strip()
PLATFORM_LAUNCH_AT = parse_datetime(_launch_at_raw) if _launch_at_raw else None
if PLATFORM_LAUNCH_AT is not None and timezone.is_naive(PLATFORM_LAUNCH_AT):
    PLATFORM_LAUNCH_AT = timezone.make_aware(
        PLATFORM_LAUNCH_AT, timezone.get_current_timezone()
    )
WAITLIST_NOTIFICATION_EMAIL = (
    env("WAITLIST_NOTIFICATION_EMAIL") or "info@club-zweisam.de"
).strip()
WAITLIST_TOKEN_TTL_DAYS = int(env("WAITLIST_TOKEN_TTL_DAYS", "7"))
WAITLIST_PENDING_RETENTION_DAYS = int(env("WAITLIST_PENDING_RETENTION_DAYS", "30"))
WAITLIST_RATE_LIMIT_SECONDS = int(env("WAITLIST_RATE_LIMIT_SECONDS", "60"))

INSTAGRAM_API_BASE_URL = (
    env("INSTAGRAM_API_BASE_URL") or "https://graph.instagram.com"
).strip().rstrip("/")
INSTAGRAM_GRAPH_API_BASE_URL = (
    env("INSTAGRAM_GRAPH_API_BASE_URL") or "https://graph.facebook.com"
).strip().rstrip("/")
INSTAGRAM_API_VERSION = (env("INSTAGRAM_API_VERSION") or "v27.0").strip()
INSTAGRAM_CACHE_STALE_DAYS = int(env("INSTAGRAM_CACHE_STALE_DAYS", "7"))

ALLOWED_HOSTS = env_list("ALLOWED_HOSTS", "localhost,127.0.0.1")
CSRF_TRUSTED_ORIGINS = env_list("CSRF_TRUSTED_ORIGINS", "")

FIELD_ENCRYPTION_KEY = env("FIELD_ENCRYPTION_KEY")
if not FIELD_ENCRYPTION_KEY:
    raise ImproperlyConfigured("FIELD_ENCRYPTION_KEY ist nicht gesetzt. Siehe .env.example.")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.sites",
    "django.contrib.sitemaps",
    "allauth",
    "allauth.account",
    "apps.core",
    "apps.accounts",
    "apps.clubroom",
    "apps.roulette",
    "apps.vitrine",
    "apps.wishes",
    "apps.playbook",
    "apps.feed",
    "apps.lounge",
    "apps.deep_talk",
    "apps.crisis",
    "apps.points",
    "apps.admin_panel",
    "apps.pages",
    "apps.calendar",
    "apps.messaging",
    "apps.gallery",
    "apps.insights",
    "apps.moments",
    "apps.preferences",
    "apps.profiles",
    "apps.proposals",
    "apps.capsules",
    "apps.content_studio",
    "rest_framework",
    "rest_framework.authtoken",
    "apps.waitlist",
    "apps.gratitude",
    "apps.api",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "allauth.account.middleware.AccountMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "apps.core.middleware.AdminAppAccessMiddleware",
    "apps.core.middleware.RelationshipPresenceMiddleware",
    "apps.core.middleware.RobotsHeaderMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "clubzweisam.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "apps.clubroom.context_processors.navigation",
                "apps.core.context_processors.live",
                "apps.core.context_processors.version",
                "apps.core.context_processors.surprise_announcement",
                "apps.pages.context_processors.site_content",
                "apps.waitlist.context_processors.prelaunch",
            ],
        },
    },
]

WSGI_APPLICATION = "clubzweisam.wsgi.application"
ASGI_APPLICATION = "clubzweisam.asgi.application"

DATABASE_URL = env("DATABASE_URL")
if DATABASE_URL:
    DATABASES = {
        "default": dj_database_url.parse(DATABASE_URL, conn_max_age=600, conn_health_checks=True)
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }

REDIS_URL = env("REDIS_URL")
if REDIS_URL:
    CACHES = {
        "default": {
            "BACKEND": "django_redis.cache.RedisCache",
            "LOCATION": REDIS_URL,
            "OPTIONS": {"CLIENT_CLASS": "django_redis.client.DefaultClient"},
        }
    }
else:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        }
    }

AUTH_USER_MODEL = "accounts.User"

SITE_ID = 1

AUTHENTICATION_BACKENDS = [
    "django.contrib.auth.backends.ModelBackend",
    "allauth.account.auth_backends.AuthenticationBackend",
]

ACCOUNT_LOGIN_METHODS = {"username", "email"}
ACCOUNT_SIGNUP_FIELDS = ["username*", "email*", "password1*", "password2*"]
ACCOUNT_EMAIL_VERIFICATION = "mandatory"
ACCOUNT_CONFIRM_EMAIL_ON_GET = True
ACCOUNT_LOGIN_ON_EMAIL_CONFIRMATION = True
ACCOUNT_EMAIL_SUBJECT_PREFIX = "[Club Zweisam] "
ACCOUNT_DEFAULT_HTTP_PROTOCOL = "https"
ACCOUNT_FORMS = {"signup": "apps.accounts.allauth_forms.ClubSignupForm"}
ACCOUNT_SIGNUP_REDIRECT_URL = "clubroom:home"
ACCOUNT_ADAPTER = "apps.accounts.adapters.ClubAccountAdapter"

LOGIN_URL = "accounts:login"
LOGIN_REDIRECT_URL = "clubroom:home"
LOGOUT_REDIRECT_URL = "clubroom:home"

INVITATION_TTL_DAYS = int(env("INVITATION_TTL_DAYS", "7"))
ROULETTE_ANSWER_RETENTION_DAYS = int(env("ROULETTE_ANSWER_RETENTION_DAYS", "30"))
PLAYBOOK_DAILY_LIMIT = int(env("PLAYBOOK_DAILY_LIMIT", "3"))
PORTAL_BASE_URL = env("PORTAL_BASE_URL", "https://club-zweisam.localhost")
GOOGLE_SITE_VERIFICATION = env("GOOGLE_SITE_VERIFICATION", "")
BING_SITE_VERIFICATION = env("BING_SITE_VERIFICATION", "")
POINTS_DAILY_CAP = int(env("POINTS_DAILY_CAP", "10"))
POINTS_CHALLENGE_DAILY_CAP = int(env("POINTS_CHALLENGE_DAILY_CAP", "3"))
WISH_RETENTION_DAYS = int(env("WISH_RETENTION_DAYS", "90"))
SURPRISE_GRACE_DAYS_ADVENT = int(env("SURPRISE_GRACE_DAYS_ADVENT", "3"))
SURPRISE_GRACE_DAYS_WEEKEND = int(env("SURPRISE_GRACE_DAYS_WEEKEND", "1"))
SURPRISE_GRACE_DAYS_THEME_WEEK = int(env("SURPRISE_GRACE_DAYS_THEME_WEEK", "1"))

CONTENT_STUDIO_ENABLED = env_bool("CONTENT_STUDIO_ENABLED", False)
AI_PROVIDER = (env("AI_PROVIDER", "null") or "null").strip().lower()
AI_BASE_URL = env("AI_BASE_URL", "https://api.openai.com/v1")
AI_API_KEY = env("AI_API_KEY", "")
AI_MODEL = env("AI_MODEL", "")
AI_TIMEOUT_SECONDS = int(env("AI_TIMEOUT_SECONDS", "30"))
CONTENT_ROTATION_ENABLED = env_bool("CONTENT_ROTATION_ENABLED", True)
CONTENT_ROTATION_COOLDOWN_DAYS = int(env("CONTENT_ROTATION_COOLDOWN_DAYS", "90"))
ROULETTE_QUESTIONS_PER_ROUND = int(env("ROULETTE_QUESTIONS_PER_ROUND", "8"))

RELATIONSHIP_PRESENCE_TTL_SECONDS = int(env("RELATIONSHIP_PRESENCE_TTL_SECONDS", "180"))
RELATIONSHIP_PRESENCE_WRITE_SECONDS = int(env("RELATIONSHIP_PRESENCE_WRITE_SECONDS", "60"))

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "de-de"
TIME_ZONE = "Europe/Berlin"
USE_I18N = True
USE_TZ = True

LIVE_UPDATES_ENABLED = env_bool("LIVE_UPDATES_ENABLED", True)
LIVE_POLL_DEFAULT_MS = int(env("LIVE_POLL_DEFAULT_MS", "4000"))
LIVE_POLL_FAST_MS = int(env("LIVE_POLL_FAST_MS", "2000"))
LIVE_POLL_SLOW_MS = int(env("LIVE_POLL_SLOW_MS", "10000"))

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}

MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

EMAIL_BACKEND = env("EMAIL_BACKEND", "django.core.mail.backends.smtp.EmailBackend")
EMAIL_HOST = env("EMAIL_HOST", "mailhog")
EMAIL_PORT = int(env("EMAIL_PORT", "1025"))
EMAIL_HOST_USER = env("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = env("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = env_bool("EMAIL_USE_TLS", False)
EMAIL_USE_SSL = env_bool("EMAIL_USE_SSL", False)
EMAIL_TIMEOUT = int(env("EMAIL_TIMEOUT", "10"))
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", "noreply@club-zweisam.local")

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework.authentication.SessionAuthentication",
        "rest_framework.authentication.TokenAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.LimitOffsetPagination",
    "PAGE_SIZE": 50,
}
SERVER_EMAIL = DEFAULT_FROM_EMAIL

SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
USE_X_FORWARDED_HOST = True
SESSION_COOKIE_HTTPONLY = True
CSRF_COOKIE_HTTPONLY = False
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"
X_FRAME_OPTIONS = "DENY"
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {
        "sensitive": {
            "()": "apps.core.logging.SensitiveFilter",
        },
    },
    "formatters": {
        "json": {
            "()": "apps.core.logging.JsonFormatter",
        },
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "json",
            "filters": ["sensitive"],
        },
    },
    "root": {"handlers": ["console"], "level": "INFO"},
}
