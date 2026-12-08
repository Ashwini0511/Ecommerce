"""Environment-driven configuration. Nothing secret lives in source.

Values come from environment variables (optionally a local, git-ignored `.env`).
The application database is MySQL; SQLite is only accepted by the test configuration.
"""
import os
import secrets
from decimal import Decimal, InvalidOperation
from pathlib import Path

from sqlalchemy.engine import make_url

BASE_DIR = Path(__file__).resolve().parent.parent
ENVIRONMENTS = ("development", "testing", "production")
_PLACEHOLDER_PREFIXES = ("change-me", "your", "changeme")


class ConfigError(RuntimeError):
    """Raised when the environment is not safe/complete enough to start."""


def _env(name, default=None):
    value = os.environ.get(name)
    return value if value not in (None, "") else default


def _bool(name, default):
    value = _env(name)
    return default if value is None else value.strip().lower() in ("1", "true", "yes", "on")


def _int(name, default):
    try:
        return int(_env(name, default))
    except (TypeError, ValueError) as exc:
        raise ConfigError(f"{name} must be an integer") from exc


def _decimal(name, default):
    try:
        return Decimal(str(_env(name, default)))
    except InvalidOperation as exc:
        raise ConfigError(f"{name} must be a number") from exc


def resolve_environment(name=None):
    env = (name or _env("APP_ENV") or _env("FLASK_ENV") or "development").lower()
    if env not in ENVIRONMENTS:
        raise ConfigError(f"Unknown environment {env!r}; expected one of {ENVIRONMENTS}")
    return env


def _database_uri(env):
    if env == "testing":
        return _env("TEST_DATABASE_URL", "sqlite:///:memory:")
    uri = _env("DATABASE_URL")
    if not uri:
        raise ConfigError(
            "DATABASE_URL is not set. Configure MySQL, e.g. "
            "mysql+pymysql://USER:PASSWORD@localhost:3306/pottery_marketplace (see .env.example)."
        )
    url = make_url(uri)
    if url.drivername == "mysql":
        url = url.set(drivername="mysql+pymysql")
    if not url.drivername.startswith("mysql"):
        raise ConfigError("DATABASE_URL must be a MySQL URL (mysql+pymysql://...).")
    if "charset" not in url.query:
        url = url.update_query_dict({"charset": "utf8mb4"})
    return url.render_as_string(hide_password=False)


def build_config(name=None) -> dict:
    """Return a Flask config mapping for the given (or detected) environment."""
    env = resolve_environment(name)
    production, testing = env == "production", env == "testing"

    upload = Path(_env("UPLOAD_FOLDER", str(BASE_DIR / "static" / "uploads")))
    if not upload.is_absolute():
        upload = BASE_DIR / upload

    cfg = {
        "ENV_NAME": env,
        "TESTING": testing,
        "DEBUG": _bool("DEBUG", default=(env == "development")),
        "SITE_NAME": _env("SITE_NAME", "Mitti Marketplace"),
        "SUPPORT_EMAIL": _env("SUPPORT_EMAIL", "support@example.com"),
        "SQLALCHEMY_TRACK_MODIFICATIONS": False,
        "UPLOAD_FOLDER": str(upload),
        "MAX_CONTENT_LENGTH": _int("MAX_UPLOAD_MB", 8) * 1024 * 1024,
        "MAX_IMAGE_PIXELS": 40_000_000,
        "ITEMS_PER_PAGE": _int("ITEMS_PER_PAGE", 12),
        # Shipping policy is a business decision (still open): defaults make shipping free until configured.
        "SHIPPING_FLAT_FEE": _decimal("SHIPPING_FLAT_FEE", "0"),
        "FREE_SHIPPING_THRESHOLD": _decimal("FREE_SHIPPING_THRESHOLD", "0"),
        # Sessions / cookies
        "SESSION_COOKIE_HTTPONLY": True,
        "SESSION_COOKIE_SAMESITE": "Lax",
        "SESSION_COOKIE_SECURE": _bool("SESSION_COOKIE_SECURE", default=production),
        "REMEMBER_COOKIE_HTTPONLY": True,
        "REMEMBER_COOKIE_SAMESITE": "Lax",
        "REMEMBER_COOKIE_SECURE": production,
        "PERMANENT_SESSION_LIFETIME": _int("SESSION_LIFETIME_DAYS", 7) * 86400,
        "WTF_CSRF_ENABLED": not testing,
        # Rate limiting (in-memory is fine for one instance; point at Redis when scaling out)
        "RATELIMIT_ENABLED": not testing,
        "RATELIMIT_STORAGE_URI": _env("RATELIMIT_STORAGE_URI", "memory://"),
        # Mail: console prints to the log (development); smtp works with Amazon SES SMTP credentials
        "MAIL_BACKEND": _env("MAIL_BACKEND", "console"),
        "MAIL_SERVER": _env("MAIL_SERVER"),
        "MAIL_PORT": _int("MAIL_PORT", 587),
        "MAIL_USERNAME": _env("MAIL_USERNAME"),
        "MAIL_PASSWORD": _env("MAIL_PASSWORD"),
        "MAIL_USE_TLS": _bool("MAIL_USE_TLS", True),
        "MAIL_DEFAULT_SENDER": _env("MAIL_DEFAULT_SENDER", "no-reply@example.com"),
        # Ops
        "TRUST_PROXY": _bool("TRUST_PROXY", default=False),
        "LOG_LEVEL": _env("LOG_LEVEL", "WARNING" if production else "INFO").upper(),
        "LOG_FILE": _env("LOG_FILE"),
        "SQLALCHEMY_DATABASE_URI": _database_uri(env),
    }
    if not cfg["SQLALCHEMY_DATABASE_URI"].startswith("sqlite"):
        cfg["SQLALCHEMY_ENGINE_OPTIONS"] = {"pool_pre_ping": True, "pool_recycle": 280}

    secret = _env("SECRET_KEY")
    if testing:
        secret = secret or "testing-only-secret-key"
    elif production:
        if not secret:
            raise ConfigError("SECRET_KEY must be set in production")
        if len(secret) < 32 or secret.lower().startswith(_PLACEHOLDER_PREFIXES):
            raise ConfigError("SECRET_KEY is too short or still a placeholder value")
    elif not secret:
        secret = secrets.token_hex(32)  # ephemeral: sessions reset on every restart
        cfg["EPHEMERAL_SECRET_KEY"] = True
    cfg["SECRET_KEY"] = secret

    if production and cfg["DEBUG"]:
        raise ConfigError("DEBUG must not be enabled in production")
    if production and cfg["MAIL_BACKEND"] == "smtp" and not cfg["MAIL_SERVER"]:
        raise ConfigError("MAIL_SERVER must be set when MAIL_BACKEND=smtp")
    return cfg
