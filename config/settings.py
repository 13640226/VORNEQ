"""
Django settings for Saman Kherad.

Development / Production aware configuration.
"""

import logging
import os
from pathlib import Path

from csp.constants import NONE, SELF, UNSAFE_INLINE
import dj_database_url
from django.core.exceptions import ImproperlyConfigured


BASE_DIR = Path(__file__).resolve().parent.parent

VORNEQ_ALLOWED_ENVS = frozenset({"development", "staging", "production"})
VORNEQ_ENV = os.environ.get("VORNEQ_ENV")

if not VORNEQ_ENV:
    raise ImproperlyConfigured(
        "VORNEQ_ENV is unset. "
        "Must be one of: development, staging, production. "
        "See .env.example for configuration guidance."
    )

if VORNEQ_ENV not in VORNEQ_ALLOWED_ENVS:
    raise ImproperlyConfigured(
        f"VORNEQ_ENV={VORNEQ_ENV!r} is invalid. "
        "Must be one of: development, staging, production. "
        "See .env.example for configuration guidance."
    )


def env_bool(name, default=False):
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def env_list(name, default=""):
    value = os.environ.get(name, default)
    return [item.strip() for item in value.split(",") if item.strip()]


DEVELOPMENT_SECRET_KEY = "django-insecure-development-only-change-me"
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY") or DEVELOPMENT_SECRET_KEY

if VORNEQ_ENV == "production" and (
    not os.environ.get("DJANGO_SECRET_KEY", "").strip()
    or SECRET_KEY == DEVELOPMENT_SECRET_KEY
):
    raise ImproperlyConfigured(
        "DJANGO_SECRET_KEY must be explicitly configured with a non-development "
        "value when VORNEQ_ENV=production."
    )

DEBUG = env_bool("DJANGO_DEBUG", True)

if VORNEQ_ENV == "production" and DEBUG:
    raise ImproperlyConfigured(
        "VORNEQ_ENV=production and DEBUG=True. "
        "Production MUST NOT run with DEBUG enabled. "
        "See .env.example for configuration guidance."
    )

if VORNEQ_ENV == "staging" and DEBUG:
    logging.getLogger(__name__).warning(
        "VORNEQ_ENV=staging with DEBUG=True. Allowed but not recommended."
    )

ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "127.0.0.1,localhost")
CSRF_TRUSTED_ORIGINS = env_list(
    "DJANGO_CSRF_TRUSTED_ORIGINS",
    "http://127.0.0.1:8000,http://localhost:8000",
)


INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.sites",
    "allauth",
    "allauth.account",
    "allauth.socialaccount",
    "axes",
    "csp",
    "django_prometheus",
    "apps.platform_shell.apps.PlatformShellConfig",
    "library",
    "marketplace",
    "apps.evidence.apps.EvidenceConfig",
    "apps.graph.apps.GraphConfig",
    "apps.core.apps.CoreConfig",
    "apps.verification.apps.VerificationConfig",
    "apps.audit.apps.AuditConfig",
    "apps.profiles.apps.ProfilesConfig",
    "apps.content.apps.ContentConfig",
    "apps.media.apps.MediaConfig",
    "apps.notes.apps.NotesConfig",
    "apps.research.apps.ResearchConfig",
    "apps.documents.apps.DocumentsConfig",
    "apps.search.apps.SearchConfig",
    "apps.ai_core.apps.AICoreConfig",
    "apps.ai_ledger.apps.AILedgerConfig",
    "apps.music_studio.apps.MusicStudioConfig",
    "apps.memory.apps.MemoryConfig",
]


MIDDLEWARE = [
    "django_prometheus.middleware.PrometheusBeforeMiddleware",
    "config.observability.RequestObservabilityMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "csp.middleware.CSPMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "apps.music_studio.audio_ingress.AudioIngressMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "allauth.account.middleware.AccountMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "axes.middleware.AxesMiddleware",
    "django_prometheus.middleware.PrometheusAfterMiddleware",
]


ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"


TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.template.context_processors.debug",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "django.template.context_processors.i18n",
                "apps.platform_shell.context_processors.platform_shell",
            ],
        },
    },
]


_DATABASE_URL = os.environ.get("DATABASE_URL")
if _DATABASE_URL:
    DATABASES = {"default": dj_database_url.parse(_DATABASE_URL, conn_max_age=600)}
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }


def ai_ledger_database_config(default, *, ssl_require=False):
    """Shared prepaid AI ledger: a SEPARATE database shared by Staging and
    Production (VORNEQ_AI_LEDGER_DATABASE_URL). Without that variable a
    distinct placeholder alias exists only so tests can create a disposable
    ledger database; the ledger itself stays disabled (fail closed)."""
    url = os.environ.get("VORNEQ_AI_LEDGER_DATABASE_URL")
    if url:
        return dj_database_url.parse(url, conn_max_age=0, ssl_require=ssl_require)
    config = dict(default)
    name = str(config.get("NAME") or "vorneq")
    if config.get("ENGINE", "").endswith("sqlite3"):
        config["NAME"] = str(BASE_DIR / "ai_ledger.sqlite3")
    else:
        config["NAME"] = name + "_ai_ledger"
    config["CONN_MAX_AGE"] = 0
    return config


DATABASES["ai_ledger"] = ai_ledger_database_config(DATABASES["default"])
DATABASE_ROUTERS = ["apps.ai_ledger.router.AILedgerRouter"]


AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME":
        "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",
    },
    {
        "NAME":
        "django.contrib.auth.password_validation.MinimumLengthValidator",
    },
    {
        "NAME":
        "django.contrib.auth.password_validation.CommonPasswordValidator",
    },
    {
        "NAME":
        "django.contrib.auth.password_validation.NumericPasswordValidator",
    },
]


LANGUAGE_CODE = os.environ.get("VORNEQ_DEFAULT_LANGUAGE", "fa")
LANGUAGES = [
    ("fa", "فارسی"),
    ("en", "English"),
    ("de", "Deutsch"),
]
TIME_ZONE = "Asia/Tehran"
USE_I18N = True
USE_TZ = True
LOCALE_PATHS = [BASE_DIR / "locale"]


STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "assets", BASE_DIR / "static"]

STORAGES = {
    "default": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
    },
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage",
    },
}

MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
SITE_ID = 1
VORNEQ_PUBLIC_DOMAIN = os.environ.get("VORNEQ_PUBLIC_DOMAIN", "")
ACCOUNT_EMAIL_SUBJECT_PREFIX = "[VORNEQ] "


AUTHENTICATION_BACKENDS = [
    "axes.backends.AxesStandaloneBackend",
    "django.contrib.auth.backends.ModelBackend",
    "allauth.account.auth_backends.AuthenticationBackend",
]

LOGIN_URL = "account_login"
LOGIN_REDIRECT_URL = "home"
LOGOUT_REDIRECT_URL = "home"
ACCOUNT_LOGOUT_REDIRECT_URL = "home"
ACCOUNT_LOGOUT_ON_GET = False

ACCOUNT_LOGIN_METHODS = {"username", "email"}
ACCOUNT_SIGNUP_FIELDS = [
    "username*",
    "email*",
    "password1*",
    "password2*",
]
ACCOUNT_UNIQUE_EMAIL = True
ACCOUNT_EMAIL_VERIFICATION = os.environ.get(
    "ACCOUNT_EMAIL_VERIFICATION",
    "none" if DEBUG else "mandatory",
)
ACCOUNT_PREVENT_ENUMERATION = True
ACCOUNT_SESSION_REMEMBER = True
ACCOUNT_LOGIN_ON_EMAIL_CONFIRMATION = False
ACCOUNT_ADAPTER = "apps.core.account_adapter.AccountAdapter"
# PRIVACY-01: hosted registration stays closed until the privacy policy is published.
VORNEQ_SIGNUP_OPEN = env_bool("VORNEQ_SIGNUP_OPEN", VORNEQ_ENV == "development")
# Links to legal notice and privacy policy; switch on after both texts are published.
VORNEQ_LEGAL_LINKS_ENABLED = env_bool("VORNEQ_LEGAL_LINKS_ENABLED", False)
# Sign-in records (user name, IP address, browser) are deleted after this many days.
VORNEQ_LOGIN_RECORD_DAYS = 90
# ACCOUNT-01: page for deleting the own account. Accepted requests are carried out even when off.
VORNEQ_ACCOUNT_DELETION_ENABLED = env_bool("VORNEQ_ACCOUNT_DELETION_ENABLED", False)

ACCOUNT_RATE_LIMITS = {
    "login": "20/m/ip",
    "login_failed": "10/m/ip,5/5m/key",
    "signup": "5/10m/ip",
    "reset_password": "5/15m/ip,3/15m/key",
    "reset_password_from_key": "10/m/ip",
}
ALLAUTH_TRUSTED_PROXY_COUNT = int(
    os.environ.get("ALLAUTH_TRUSTED_PROXY_COUNT", "0")
)
ALLAUTH_TRUSTED_CLIENT_IP_HEADER = (
    os.environ.get("ALLAUTH_TRUSTED_CLIENT_IP_HEADER") or None
)

SOCIALACCOUNT_AUTO_SIGNUP = True
SOCIALACCOUNT_LOGIN_ON_GET = False


if DEBUG:
    EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"
else:
    EMAIL_BACKEND = os.environ.get(
        "EMAIL_BACKEND",
        "django.core.mail.backends.smtp.EmailBackend",
    )
    EMAIL_HOST = os.environ.get("EMAIL_HOST", "")
    EMAIL_PORT = int(os.environ.get("EMAIL_PORT", "587"))
    EMAIL_HOST_USER = os.environ.get("EMAIL_HOST_USER", "")
    EMAIL_HOST_PASSWORD = os.environ.get("EMAIL_HOST_PASSWORD", "")
    EMAIL_USE_TLS = env_bool("EMAIL_USE_TLS", True)
    EMAIL_TIMEOUT = 10

DEFAULT_FROM_EMAIL = os.environ.get(
    "DEFAULT_FROM_EMAIL",
    "VORNEQ <noreply@localhost>",
)


REDIS_URL = os.environ.get("REDIS_URL")
if REDIS_URL:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.redis.RedisCache",
            "LOCATION": REDIS_URL,
            "TIMEOUT": 300,
        }
    }
else:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "saman-kherad-local-cache",
            "TIMEOUT": 300,
        }
    }


AXES_ENABLED = True
AXES_FAILURE_LIMIT = 5
AXES_COOLOFF_TIME = 1
AXES_LOCKOUT_PARAMETERS = [["username", "ip_address"]]
# SEC-02: same client address as allauth (see ALLAUTH_TRUSTED_* above).
AXES_CLIENT_IP_CALLABLE = "apps.core.client_ip.axes_client_ip"
AXES_RESET_ON_SUCCESS = True
AXES_ENABLE_ADMIN = True
AXES_VERBOSE = DEBUG

SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"
X_FRAME_OPTIONS = "DENY"
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"

CONTENT_SECURITY_POLICY = {
    "DIRECTIVES": {
        "default-src": [SELF],
        "script-src": [SELF],
        "style-src": [SELF, UNSAFE_INLINE],
        "img-src": [SELF, "data:", "blob:", "https:"],
        "font-src": [SELF, "data:"],
        "connect-src": [SELF],
        "media-src": [SELF, "https:"],
        "frame-src": [SELF],
        "frame-ancestors": [NONE],
        "object-src": [NONE],
        "base-uri": [SELF],
        "form-action": [SELF],
    }
}

if not DEBUG:
    SECURE_SSL_REDIRECT = True
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_HSTS_SECONDS = 31536000
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    CONTENT_SECURITY_POLICY["DIRECTIVES"]["upgrade-insecure-requests"] = True


# CAP-ACTOR-02: staging-only actor-binding diagnostic. Off by default; it is
# also never active outside VORNEQ_ENV=staging (apps/platform_shell/diagnostics.py).
VORNEQ_ACTOR_DIAGNOSTICS_ENABLED = env_bool("VORNEQ_ACTOR_DIAGNOSTICS_ENABLED", False)
VORNEQ_ACTOR_DIAGNOSTICS_IDENTITY_ID = os.environ.get("VORNEQ_ACTOR_DIAGNOSTICS_IDENTITY_ID", "")
if VORNEQ_ACTOR_DIAGNOSTICS_ENABLED and VORNEQ_ENV != "staging":
    logging.getLogger(__name__).warning(
        "VORNEQ_ACTOR_DIAGNOSTICS_ENABLED is ignored outside VORNEQ_ENV=staging."
    )
    VORNEQ_ACTOR_DIAGNOSTICS_ENABLED = False

PROMETHEUS_EXPORT_MIGRATIONS = False
VORNEQ_METRICS_TOKEN = os.environ.get("VORNEQ_METRICS_TOKEN")

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "structured": {
            "()": "config.observability.build_processor_formatter",
        },
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "structured",
        },
    },
    "root": {
        "handlers": ["console"],
        "level": os.environ.get("DJANGO_LOG_LEVEL", "INFO"),
    },
    "loggers": {
        "django": {
            "handlers": ["console"],
            "level": os.environ.get("DJANGO_LOG_LEVEL", "INFO"),
            "propagate": False,
        },
        "axes": {
            "handlers": ["console"],
            "level": "WARNING",
            "propagate": False,
        },
    },
}

# Staging owner-approved, SHA-pinned trial, default OFF. A separate
# runtime guard enforces owner account, authorized commit/service, actor ID,
# exact model and a durable PostgreSQL cost-reservation budget.
# No setting here is itself an owner authorization or Production permission.
VORNEQ_AI_STAGING_TRIAL_ENABLED = (
    VORNEQ_ENV == "staging" and env_bool("VORNEQ_AI_STAGING_TRIAL_ENABLED", False)
)
VORNEQ_AI_STAGING_OWNER_AUTH = os.environ.get("VORNEQ_AI_STAGING_OWNER_AUTH", "")
VORNEQ_AI_STAGING_AUTHORIZED_SHA = os.environ.get("VORNEQ_AI_STAGING_AUTHORIZED_SHA", "")
VORNEQ_AI_STAGING_APPROVED_MODEL = os.environ.get("VORNEQ_AI_STAGING_APPROVED_MODEL", "")
VORNEQ_AI_STAGING_ALLOWED_USER_IDS = os.environ.get("VORNEQ_AI_STAGING_ALLOWED_USER_IDS", "")


def _staging_int(name):
    value = os.environ.get(name, "")
    return int(value) if value.isascii() and value.isdecimal() and len(value) <= 9 else 0


def _production_cap(value, default):
    """Missing uses the approved default; 0 or an unreadable value stops new questions."""
    value = value.strip()
    if not value:
        return default
    return int(value) if value.isascii() and value.isdecimal() and len(value) <= 9 else 0


# LED-01: PRODUCTION money ceilings per UTC day in micro-USD (1_000_000 = 1 USD),
# enforced inside the locked ledger reservation. Owner decision 2026-12-25.
VORNEQ_AI_PRODUCTION_DAILY_CAP_MICROUSD = _production_cap(
    os.environ.get("VORNEQ_AI_PRODUCTION_DAILY_CAP_MICROUSD", ""), 1_000_000)
VORNEQ_AI_PRODUCTION_USER_DAILY_CAP_MICROUSD = _production_cap(
    os.environ.get("VORNEQ_AI_PRODUCTION_USER_DAILY_CAP_MICROUSD", ""), 500_000)

VORNEQ_AI_STAGING_DAILY_CAP_MICROUSD = _staging_int("VORNEQ_AI_STAGING_DAILY_CAP_MICROUSD")
VORNEQ_AI_STAGING_RESERVE_MICROUSD = _staging_int("VORNEQ_AI_STAGING_RESERVE_MICROUSD")
VORNEQ_AI_STAGING_MAX_DAILY_REQUESTS = _staging_int("VORNEQ_AI_STAGING_MAX_DAILY_REQUESTS")
# Explicit owner-only STAGING opt-in. Never enabled in production or by default.
# V4-01: "unmetered" only skips the legacy per-day application counter
# (apps.ai_core.staging_budget). It NEVER bypasses the shared prepaid ledger:
# every hosted paid text call is ledger-bound (apps.ai_core.paid_provider), and
# the ledger applies its own staging daily ceiling independently of this flag.
VORNEQ_AI_STAGING_UNMETERED = (
    VORNEQ_ENV == "staging" and env_bool("VORNEQ_AI_STAGING_UNMETERED", False)
)

# G-02: a hosted runtime (Render sets RENDER / RENDER_SERVICE_ID) never uses the
# development AI path, even if VORNEQ_ENV=development is configured there.
_VORNEQ_HOSTED_RUNTIME = bool(os.environ.get("RENDER") or os.environ.get("RENDER_SERVICE_ID"))
_VORNEQ_AI_DEV_PATH = VORNEQ_ENV == "development" and not _VORNEQ_HOSTED_RUNTIME

# Offline Phase A and grounded Phase B are opt-in on development, or on
# staging only after the separate trial flag and each component flag are set.
# Production remains impossible even if all flags are supplied.
VORNEQ_AI_CORE_ENABLED = (
    _VORNEQ_AI_DEV_PATH or VORNEQ_AI_STAGING_TRIAL_ENABLED
) and env_bool("VORNEQ_AI_CORE_ENABLED", False)
VORNEQ_AI_PHASE_B_ENABLED = (
    _VORNEQ_AI_DEV_PATH or VORNEQ_AI_STAGING_TRIAL_ENABLED
) and env_bool("VORNEQ_AI_PHASE_B_ENABLED", False)

# Global AI V1 (public web retrieval + grounded answer). Default OFF, requires
# Phase B (development path or authorized staging trial); Production impossible.
# Has its own request quota and never inherits VORNEQ_AI_STAGING_UNMETERED.
VORNEQ_GLOBAL_AI_ENABLED = VORNEQ_AI_PHASE_B_ENABLED and env_bool("VORNEQ_GLOBAL_AI_ENABLED", False)
# Staging-only request recovery. Default OFF, requires shared Redis and separate rollout approval.
VORNEQ_AI_CHAT_RECOVERY_ENABLED = (
    VORNEQ_ENV == "staging" and env_bool("VORNEQ_AI_CHAT_RECOVERY_ENABLED", False)
)
# Production requires its own owner-approved opt-in and a migrated durable guard.
# The staging trial flag cannot enable recovery in Production.
VORNEQ_AI_CHAT_RECOVERY_PRODUCTION_ENABLED = (
    VORNEQ_ENV == "production"
    and env_bool("VORNEQ_AI_CHAT_RECOVERY_PRODUCTION_ENABLED", False)
)
# Shared prepaid budget ledger (one authority for Staging AND Production).
# Disabled unless explicitly configured; never inferred from other flags.
# WP-02 / ADR-022: local mode is a draft LAB candidate only; shared remains the default.
VORNEQ_AI_LEDGER_MODE = os.environ.get("VORNEQ_AI_LEDGER_MODE", "shared")
if VORNEQ_AI_LEDGER_MODE not in ("shared", "local"):
    raise ImproperlyConfigured("VORNEQ_AI_LEDGER_MODE must be 'shared' or 'local'.")
# RECOVERY-28F: a configuration flag must not qualify a financial authority.
# Local routing and migrations are LAB-only until independent admission and
# operational cutover have been qualified and separately authorized.
if VORNEQ_AI_LEDGER_MODE == "local" and VORNEQ_ENV != "development":
    raise ImproperlyConfigured("HOLD_LOCAL_LEDGER_AUTHORITY_NOT_QUALIFIED")
VORNEQ_AI_LEDGER_ENABLED = (
    VORNEQ_ENV in ("staging", "production") and env_bool("VORNEQ_AI_LEDGER_ENABLED", False)
    and bool(os.environ.get("VORNEQ_AI_LEDGER_DATABASE_URL"))
)
VORNEQ_AI_LEDGER_ID = os.environ.get("VORNEQ_AI_LEDGER_ID", "")
VORNEQ_AI_LEDGER_DB_NAME = os.environ.get("VORNEQ_AI_LEDGER_DB_NAME", "")
# Voice PR 1: independent mock-only gate, default OFF and production hard-blocked.
# Parse strictly so malformed values cannot accidentally enable the pilot.
VORNEQ_AI_VOICE_ENABLED = (
    VORNEQ_ENV in ("development", "staging")
    and os.environ.get("VORNEQ_AI_VOICE_ENABLED", "").strip().lower() in ("true", "1")
)
VORNEQ_AI_VOICE_PROVIDER = os.environ.get("VORNEQ_AI_VOICE_PROVIDER", "mock")
VORNEQ_AI_VOICE_PAID_CALLS_ENABLED = (
    os.environ.get("VORNEQ_AI_VOICE_PAID_CALLS_ENABLED", "false").strip().lower()
    not in ("false", "0", "off", "no", "")
)
_voice_ttl_raw = os.environ.get("VORNEQ_AI_VOICE_SESSION_TTL_SECONDS", "300")
VORNEQ_AI_VOICE_SESSION_TTL_SECONDS = (
    int(_voice_ttl_raw) if _voice_ttl_raw.isascii() and _voice_ttl_raw.isdecimal()
    and 1 <= len(_voice_ttl_raw) <= 4 and 30 <= int(_voice_ttl_raw) <= 3600 else None
)
VORNEQ_AI_VOICE_ALLOWED_USER_IDS = os.environ.get("VORNEQ_AI_VOICE_ALLOWED_USER_IDS", "")

# Kill switch: blocks every new model call in Staging and Production.
VORNEQ_AI_EMERGENCY_STOP = env_bool("VORNEQ_AI_EMERGENCY_STOP", False)
# Persistent AI conversations V1 (docs/ai/PERSISTENT_CONVERSATION_V1_DESIGN.md).
# Default OFF in every environment; requires ai_core.0003 to be applied.
VORNEQ_AI_CONVERSATIONS_ENABLED = env_bool("VORNEQ_AI_CONVERSATIONS_ENABLED", False)
# New pins default OFF; schema 0008 must exist before deployment.
VORNEQ_AI_MODEL_SELECTION_ENABLED = env_bool("VORNEQ_AI_MODEL_SELECTION_ENABLED", False)
# Local-only extracted file intake; hosted runtimes refuse independently.
VORNEQ_AI_FILE_INTAKE_ENABLED = env_bool("VORNEQ_AI_FILE_INTAKE_ENABLED", False)
# Owner-only feedback; new table must exist before enabling.
VORNEQ_AI_FEEDBACK_ENABLED = env_bool("VORNEQ_AI_FEEDBACK_ENABLED", False)
# Pilot access is controlled independently of the flag: "allowlist" (default,
# empty list = nobody) or "authenticated". Applies to starting conversations and
# asking; every user can always read, export and delete their OWN history.
VORNEQ_AI_CONVERSATIONS_ACTOR_POLICY = os.environ.get("VORNEQ_AI_CONVERSATIONS_ACTOR_POLICY", "allowlist")
VORNEQ_AI_CONVERSATIONS_ALLOWED_USER_IDS = os.environ.get("VORNEQ_AI_CONVERSATIONS_ALLOWED_USER_IDS", "")
# Context-aware retrieval for follow-up questions (deterministic, no model call).
# Default OFF until measured; see docs/ai/PERSISTENT_CONVERSATION_V1_DESIGN.md.
VORNEQ_AI_CONTEXT_RETRIEVAL_ENABLED = env_bool("VORNEQ_AI_CONTEXT_RETRIEVAL_ENABLED", False)
# Opt-in input budget for the central model-limit policy (apps/ai_core/model_limits.py,
# ADR-0008). Missing or malformed = legacy (200 characters / 2048 bytes).
VORNEQ_AI_CHAT_INPUT_TOKEN_BUDGET = os.environ.get("VORNEQ_AI_CHAT_INPUT_TOKEN_BUDGET", "")
# Production stays on legacy limits unless this is exactly "true" (semantics of PR #712);
# ledger and request recovery remain mandatory prerequisites.
VORNEQ_AI_CHAT_PRODUCTION_EXTENDED_INPUT = os.environ.get("VORNEQ_AI_CHAT_PRODUCTION_EXTENDED_INPUT", "") == "true"
# V7-03 (ADR-0009): gestreamte Unterhaltungsantworten + Stop. Standard aus;
# Development/Staging und Production haben getrennte Schalter (nur exakt "true").
VORNEQ_AI_CHAT_STREAMING_ENABLED = os.environ.get("VORNEQ_AI_CHAT_STREAMING_ENABLED", "") == "true"
VORNEQ_AI_CHAT_STREAMING_PRODUCTION_ENABLED = (
    os.environ.get("VORNEQ_AI_CHAT_STREAMING_PRODUCTION_ENABLED", "") == "true")
# V7-03.1a (ADR-0010): dauerhafte Antwort-Jobs (PostgreSQL-Queue). Standard aus;
# Development/Staging und Production getrennt. Kapazitäten sind Betriebswerte,
# keine Produktgrenzen; ungültige Werte fallen auf die Standardwerte zurück.
VORNEQ_AI_CHAT_JOBS_ENABLED = os.environ.get("VORNEQ_AI_CHAT_JOBS_ENABLED", "") == "true"
VORNEQ_AI_CHAT_JOBS_PRODUCTION_ENABLED = os.environ.get("VORNEQ_AI_CHAT_JOBS_PRODUCTION_ENABLED", "") == "true"
VORNEQ_AI_CHAT_JOBS_MAX_ACTIVE_GLOBAL = os.environ.get("VORNEQ_AI_CHAT_JOBS_MAX_ACTIVE_GLOBAL", "")
VORNEQ_AI_CHAT_JOBS_MAX_ACTIVE_PER_USER = os.environ.get("VORNEQ_AI_CHAT_JOBS_MAX_ACTIVE_PER_USER", "")
VORNEQ_AI_CHAT_JOB_LEASE_SECONDS = os.environ.get("VORNEQ_AI_CHAT_JOB_LEASE_SECONDS", "")
VORNEQ_AI_CHAT_JOB_DEADLINE_SECONDS = os.environ.get("VORNEQ_AI_CHAT_JOB_DEADLINE_SECONDS", "")
# Classification-only groundwork; no provider mode is enabled by this flag yet.
VORNEQ_AI_GENERAL_KNOWLEDGE_ENABLED = os.environ.get("VORNEQ_AI_GENERAL_KNOWLEDGE_ENABLED", "") == "true"
# CHAT-SOURCES-01: search public sources before the uncited knowledge route. Default OFF;
# has no effect unless VORNEQ_AI_GENERAL_KNOWLEDGE_ENABLED is also "true".
VORNEQ_AI_CHAT_SOURCES_FIRST_ENABLED = os.environ.get("VORNEQ_AI_CHAT_SOURCES_FIRST_ENABLED", "") == "true"
# SEARCH-01: button "Search public sources" on the search page (Wikipedia, free, no model call).
# On by default; "false" switches it off without a release.
VORNEQ_SEARCH_PUBLIC_SOURCES_ENABLED = os.environ.get("VORNEQ_SEARCH_PUBLIC_SOURCES_ENABLED", "true") == "true"
VORNEQ_AI_CHAT_BUDGET_MODEL = os.environ.get("VORNEQ_AI_CHAT_BUDGET_MODEL", "")
VORNEQ_AI_CHAT_OUTPUT_TOKEN_BUDGET = os.environ.get("VORNEQ_AI_CHAT_OUTPUT_TOKEN_BUDGET", "")
VORNEQ_AI_CHAT_MODEL_CONTEXT_TOKENS = os.environ.get("VORNEQ_AI_CHAT_MODEL_CONTEXT_TOKENS", "")
VORNEQ_AI_CONVERSATION_MAX_MESSAGES = 500
VORNEQ_AI_CONVERSATIONS_PER_USER = 200
VORNEQ_AI_CONVERSATION_TRASH_DAYS = 30
# K-01a: default OFF; routes and navigation exist only when on at start-up. Apply the
# migration research.0001 before the code (docs/architecture/FORSCHUNGSPROJEKT_K01A_V1.md).
VORNEQ_RESEARCH_ENABLED = env_bool("VORNEQ_RESEARCH_ENABLED", False)
# The trash counts towards the number of projects.
VORNEQ_RESEARCH_MAX_PROJECTS = 100
VORNEQ_RESEARCH_MAX_ITEMS = 200
VORNEQ_RESEARCH_TRASH_DAYS = 30
VORNEQ_RESEARCH_AUDIT_DAYS = 90  # AR-12: events about deleted projects, as long as sign-in records
VORNEQ_RESEARCH_MAX_EXPORT_BYTES = 5 * 1024 * 1024
VORNEQ_RESEARCH_MAX_EXPORT_MESSAGES = 10_000
VORNEQ_AI_CONTEXT_TURNS = 6
VORNEQ_AI_CONTEXT_MAX_CHARS = 3000
# MEMORY-01 (docs/ai/MEMORY_01_DESIGN.md): default OFF in every environment, only
# the exact value "true" enables a layer; each layer requires the previous one
# (apps/memory/flags.py). Schema memory.0001 must exist before enabling. No flag
# authorizes a paid provider; the embedding provider is mock-only.
VORNEQ_MEMORY_ENABLED = os.environ.get("VORNEQ_MEMORY_ENABLED", "") == "true"
# MUSIC-STUDIO-01: default OFF; no URL is exposed yet.
VORNEQ_MUSIC_STUDIO_ENABLED = env_bool("VORNEQ_MUSIC_STUDIO_ENABLED", False)
VORNEQ_MUSIC_STUDIO_WORKSPACE_ENABLED = env_bool("VORNEQ_MUSIC_STUDIO_WORKSPACE_ENABLED", False)
VORNEQ_MUSIC_PLAYBACK_ENABLED = env_bool("VORNEQ_MUSIC_PLAYBACK_ENABLED", False)
VORNEQ_MUSIC_AUDIO_LIBRARY_ENABLED = env_bool("VORNEQ_MUSIC_AUDIO_LIBRARY_ENABLED", False)
VORNEQ_MEMORY_RETRIEVAL_ENABLED = os.environ.get("VORNEQ_MEMORY_RETRIEVAL_ENABLED", "") == "true"
VORNEQ_MEMORY_CONTEXT_ENABLED = os.environ.get("VORNEQ_MEMORY_CONTEXT_ENABLED", "") == "true"
VORNEQ_MEMORY_AUTO_CAPTURE_ENABLED = False  # reserved; not implemented
VORNEQ_MEMORY_EMBEDDING_PROVIDER = os.environ.get("VORNEQ_MEMORY_EMBEDDING_PROVIDER", "mock")
VORNEQ_MEMORY_LIMITS = {}
# V3 response engine: opt-in only for development or staging, never Production.
VORNEQ_AI_RESPONSE_V3_ENABLED = (
    VORNEQ_ENV in ("development", "staging")
    and env_bool("VORNEQ_AI_RESPONSE_V3_ENABLED", False)
)
# Stage 2 is OFF unless the Stage 1 pilot is already enabled in dev/staging.
# No Production variable can activate this path.
VORNEQ_AI_RESPONSE_V3_STAGE2_ENABLED = (
    VORNEQ_AI_RESPONSE_V3_ENABLED
    and env_bool("VORNEQ_AI_RESPONSE_V3_STAGE2_ENABLED", False)
)
# Explicit Production policy (apps/ai_core/production_policy.py). Default OFF.
VORNEQ_GLOBAL_AI_PRODUCTION_ENABLED = (
    VORNEQ_ENV == "production" and env_bool("VORNEQ_GLOBAL_AI_PRODUCTION_ENABLED", False)
)
# Optional persistent chat-only release authorization; default exact SHA.
VORNEQ_AI_CHAT_FOLLOW_OWNER_DEPLOYMENTS = env_bool("VORNEQ_AI_CHAT_FOLLOW_OWNER_DEPLOYMENTS", False)
# WP-01B: Chat release follows the owner's Render deployment (no per-SHA pin). Default off.
VORNEQ_AI_CHAT_TRUST_RENDER_DEPLOYMENT = env_bool("VORNEQ_AI_CHAT_TRUST_RENDER_DEPLOYMENT", False)
# V4-01: the ledger is mandatory on staging regardless of this flag; it now only
# selects the ledger's staging accounting mode (apps.ai_ledger.service.reserve).
VORNEQ_AI_CHAT_STAGING_PREPAID_ONLY = (
    VORNEQ_ENV == "staging" and env_bool("VORNEQ_AI_CHAT_STAGING_PREPAID_ONLY", False)
)
VORNEQ_AI_PRODUCTION_AUTHORIZED_SHA = os.environ.get("VORNEQ_AI_PRODUCTION_AUTHORIZED_SHA", "")
VORNEQ_AI_PRODUCTION_OWNER_AUTH = os.environ.get("VORNEQ_AI_PRODUCTION_OWNER_AUTH", "")
VORNEQ_AI_PRODUCTION_APPROVED_MODEL = os.environ.get("VORNEQ_AI_PRODUCTION_APPROVED_MODEL", "")
VORNEQ_AI_PRODUCTION_ALLOWED_USER_IDS = os.environ.get("VORNEQ_AI_PRODUCTION_ALLOWED_USER_IDS", "")
VORNEQ_AI_PRODUCTION_ACTOR_POLICY = os.environ.get("VORNEQ_AI_PRODUCTION_ACTOR_POLICY", "allowlist")
# Separate, default-off owner opt-in; never applies to Production or local development.
VORNEQ_GLOBAL_AI_UNLIMITED_STAGING = (
    VORNEQ_ENV == "staging" and env_bool("VORNEQ_GLOBAL_AI_UNLIMITED_STAGING", False)
)


# Phase C preview is a separate, default-off development capability.
# Never active for staging or production, even if both environment flags are set.
VORNEQ_AI_PHASE_C_ENABLED = (
    _VORNEQ_AI_DEV_PATH
    and VORNEQ_AI_PHASE_B_ENABLED
    and env_bool("VORNEQ_AI_PHASE_C_ENABLED", False)
)


# Image generation V1: strictly separate from text chat, default OFF.
# Production is blocked by the independent image policy in all cases.
VORNEQ_AI_IMAGE_ENABLED = env_bool("VORNEQ_AI_IMAGE_ENABLED", False)
# Independent UI gate. OFF by default even when a one-use paid smoke is authorized.
VORNEQ_AI_IMAGE_UI_ENABLED = env_bool("VORNEQ_AI_IMAGE_UI_ENABLED", False)
# Production Image Studio is a separate, default-closed feature; not a paid grant.
VORNEQ_AI_IMAGE_PRODUCTION_UI_ENABLED = env_bool("VORNEQ_AI_IMAGE_PRODUCTION_UI_ENABLED", False)
VORNEQ_AI_IMAGE_PRODUCTION_ENABLED = env_bool("VORNEQ_AI_IMAGE_PRODUCTION_ENABLED", False)
VORNEQ_AI_IMAGE_PRODUCTION_UNCAPPED_BUDGET = env_bool("VORNEQ_AI_IMAGE_PRODUCTION_UNCAPPED_BUDGET", False)
VORNEQ_AI_IMAGE_PRODUCTION_AUTHORIZED_SHA = os.environ.get("VORNEQ_AI_IMAGE_PRODUCTION_AUTHORIZED_SHA", "")
VORNEQ_AI_IMAGE_PRODUCTION_OWNER_AUTH = os.environ.get("VORNEQ_AI_IMAGE_PRODUCTION_OWNER_AUTH", "")
VORNEQ_AI_IMAGE_PRODUCTION_ALLOWED_USER_IDS = os.environ.get("VORNEQ_AI_IMAGE_PRODUCTION_ALLOWED_USER_IDS", "")
VORNEQ_AI_IMAGE_PAID_CALLS_ENABLED = env_bool("VORNEQ_AI_IMAGE_PAID_CALLS_ENABLED", False)
# Paid image API key is read directly from VORNEQ_OPENAI_IMAGE_API_KEY.
# It must never fall back to OPENAI_API_KEY used by chat.
VORNEQ_AI_IMAGE_PROVIDER = os.environ.get("VORNEQ_AI_IMAGE_PROVIDER", "mock")
VORNEQ_AI_IMAGE_MODEL = os.environ.get("VORNEQ_AI_IMAGE_MODEL", "gpt-image-2.6-flare")
VORNEQ_AI_IMAGE_ALLOWED_USER_IDS = os.environ.get("VORNEQ_AI_IMAGE_ALLOWED_USER_IDS", "")
VORNEQ_AI_IMAGE_AUTHORIZED_SHA = os.environ.get("VORNEQ_AI_IMAGE_AUTHORIZED_SHA", "")
VORNEQ_AI_IMAGE_OWNER_AUTH = os.environ.get("VORNEQ_AI_IMAGE_OWNER_AUTH", "")
# Separate Render Background Worker identity; defaults to no Worker. MOCK-only
# unless the independent paid-worker switch and owner grant below are also set.
VORNEQ_AI_IMAGE_WORKER_SERVICE_ID = os.environ.get("VORNEQ_AI_IMAGE_WORKER_SERVICE_ID", "")
# Paid Staging Worker: OFF by default, own owner grant, never inherited from the web grant.
VORNEQ_AI_IMAGE_PAID_WORKER_ENABLED = env_bool("VORNEQ_AI_IMAGE_PAID_WORKER_ENABLED", False)
# WP-01A: hosted Worker processes jobs only when explicitly enabled; otherwise it idles visibly.
VORNEQ_AI_IMAGE_WORKER_PROCESSING_ENABLED = env_bool("VORNEQ_AI_IMAGE_WORKER_PROCESSING_ENABLED", False)
VORNEQ_AI_IMAGE_PAID_WORKER_OWNER_AUTH = os.environ.get("VORNEQ_AI_IMAGE_PAID_WORKER_OWNER_AUTH", "")
VORNEQ_AI_IMAGE_LEDGER_ID = os.environ.get("VORNEQ_AI_IMAGE_LEDGER_ID", "")


def _image_int(name, default):
    try:
        return int(os.environ.get(name, str(default)))
    except (ValueError, TypeError):
        return 0  # fail closed without crashing Django on bad disabled-feature env

VORNEQ_AI_IMAGE_OUTPUT_TOKENS_BOUND = _image_int("VORNEQ_AI_IMAGE_OUTPUT_TOKENS_BOUND", 0)
# Separate owner-authorized release policy for the paid image web and worker.
VORNEQ_AI_IMAGE_FOLLOW_OWNER_DEPLOYMENTS = (
    VORNEQ_ENV == "staging" and env_bool("VORNEQ_AI_IMAGE_FOLLOW_OWNER_DEPLOYMENTS", False)
)
# Explicit opt-in for paid Staging images only. Default retains all daily caps.
VORNEQ_AI_IMAGE_STAGING_PREPAID_ONLY = (
    VORNEQ_ENV == "staging" and env_bool("VORNEQ_AI_IMAGE_STAGING_PREPAID_ONLY", False)
)
VORNEQ_AI_IMAGE_DAILY_CAP_MICROUSD = _image_int("VORNEQ_AI_IMAGE_DAILY_CAP_MICROUSD", 0)
VORNEQ_AI_IMAGE_DAILY_MAX_REQUESTS = _image_int("VORNEQ_AI_IMAGE_DAILY_MAX_REQUESTS", 3)
# Optional independent account-wide paid reservation count; unset preserves legacy limit.
VORNEQ_AI_IMAGE_LEDGER_DAILY_MAX_REQUESTS = (
    _image_int("VORNEQ_AI_IMAGE_LEDGER_DAILY_MAX_REQUESTS", 0)
    if "VORNEQ_AI_IMAGE_LEDGER_DAILY_MAX_REQUESTS" in os.environ else None
)
VORNEQ_AI_IMAGE_GLOBAL_DAILY_MAX_REQUESTS = _image_int("VORNEQ_AI_IMAGE_GLOBAL_DAILY_MAX_REQUESTS", 10)
# Paid path only (all default closed): worst-case ledger reservation per request
# must not exceed this; 0 keeps paid generation disabled.
VORNEQ_AI_IMAGE_MAX_REQUEST_MICROUSD = _image_int("VORNEQ_AI_IMAGE_MAX_REQUEST_MICROUSD", 0)

def _image_interval():
    try:
        value = int(os.environ.get("VORNEQ_AI_IMAGE_MIN_INTERVAL_SECONDS", "60"))
    except (TypeError, ValueError):
        return 60
    return min(value, 3600) if value >= 0 else 60

VORNEQ_AI_IMAGE_MIN_INTERVAL_SECONDS = _image_interval()
VORNEQ_AI_IMAGE_ALLOW_ZERO_INTERVAL = env_bool("VORNEQ_AI_IMAGE_ALLOW_ZERO_INTERVAL", False)
VORNEQ_AI_IMAGE_MAX_ACTIVE_JOBS_PER_USER = _image_int("VORNEQ_AI_IMAGE_MAX_ACTIVE_JOBS_PER_USER", 3)
VORNEQ_AI_IMAGE_MAX_ACTIVE_JOBS_GLOBAL = _image_int("VORNEQ_AI_IMAGE_MAX_ACTIVE_JOBS_GLOBAL", 50)

VORNEQ_AI_IMAGE_COMPLEXITY = os.environ.get("VORNEQ_AI_IMAGE_COMPLEXITY", "low")
# Server-side secret for HMAC safety_identifier; missing keeps paid generation disabled.
VORNEQ_AI_IMAGE_SAFETY_ID_KEY = os.environ.get("VORNEQ_AI_IMAGE_SAFETY_ID_KEY", "")

# Optional private, durable image bucket. No Render local disk fallback.
# Explicit configuration is required; do not inherit media/default storage.
_IMAGE_BUCKET = os.environ.get("VORNEQ_IMAGE_S3_BUCKET", "")
_IMAGE_ENDPOINT = os.environ.get("VORNEQ_IMAGE_S3_ENDPOINT_URL", "")
_IMAGE_ACCESS = os.environ.get("VORNEQ_IMAGE_S3_ACCESS_KEY_ID", "")
_IMAGE_SECRET = os.environ.get("VORNEQ_IMAGE_S3_SECRET_ACCESS_KEY", "")
if _IMAGE_BUCKET and _IMAGE_ENDPOINT and _IMAGE_ACCESS and _IMAGE_SECRET:
    # Options (incl. pinned SigV4 for R2 presigned URLs) live in config.image_storage.
    from config.image_storage import InvalidImageStorage, image_storage_options
    try:
        _IMAGE_OPTIONS = image_storage_options(
            bucket=_IMAGE_BUCKET, endpoint_url=_IMAGE_ENDPOINT,
            access_key=_IMAGE_ACCESS, secret_key=_IMAGE_SECRET,
        )
    except InvalidImageStorage:
        raise ImproperlyConfigured("invalid image storage endpoint") from None
    STORAGES["ai_images"] = {
        "BACKEND": "storages.backends.s3.S3Storage",
        "OPTIONS": _IMAGE_OPTIONS,
    }
