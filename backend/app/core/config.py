"""Environment-driven application settings.

All configuration (including secrets) comes from environment variables or a local
``backend/.env`` file, which is git-ignored. Nothing sensitive is hard-coded here.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parents[2]  # backend/
load_dotenv(BASE_DIR / ".env")

DEFAULT_DATABASE_URL = "sqlite:///./bulkpool.db"
DEFAULT_CORS_ORIGINS = (
    "http://localhost:5500",
    "http://127.0.0.1:5500",
    "http://localhost:5000",
    "http://127.0.0.1:5000",
    "https://bulkpool.vercel.app",
)
DEFAULT_ALLOWED_UPLOAD_EXT = frozenset(
    {"jpg", "jpeg", "png", "webp", "gif", "mp4", "webm", "pdf", "doc", "docx", "txt"}
)


def _normalise_sqlite_url(url: str) -> str:
    """Resolve relative SQLite paths against backend/ regardless of working directory."""
    if not url.startswith("sqlite:///"):
        return url
    path = url[len("sqlite:///"):]
    if path.startswith("/") or (len(path) > 1 and path[1] == ":"):
        return url
    return f"sqlite:///{(BASE_DIR / path).resolve().as_posix()}"


def _use_psycopg(url: str) -> str:
    """Hosts such as Neon give postgresql:// URLs; point SQLAlchemy at the installed driver."""
    for prefix in ("postgresql://", "postgres://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix):]
    return url


def _int_env(name: str, default: int, minimum: int = 1) -> int:
    try:
        value = int(os.getenv(name, str(default)).strip())
    except ValueError as exc:
        raise RuntimeError(f"{name} must be an integer >= {minimum}.") from exc
    if value < minimum:
        raise RuntimeError(f"{name} must be an integer >= {minimum}.")
    return value


@dataclass(frozen=True)
class Settings:
    database_url: str
    secret_key: str
    access_token_minutes: int
    cors_origins: tuple[str, ...]
    upload_dir: Path
    max_upload_mb: int
    max_upload_files: int
    allowed_upload_ext: frozenset[str]
    user_storage_limit_mb: int
    signed_url_seconds: int
    public_api_url: str
    storage_backend: str
    s3_bucket: str
    s3_endpoint_url: str
    s3_region: str
    app_env: str
    frontend_url: str
    trust_proxy_headers: bool
    # Email provider
    email_provider: str
    resend_api_key: str
    email_from: str
    local_outbox_dir: Path
    # SMS provider
    whatsapp_access_token: str
    whatsapp_phone_number_id: str
    whatsapp_template_name: str
    whatsapp_template_language: str
    whatsapp_api_version: str
    # Auth / rate limits
    login_max_failures: int
    login_lockout_minutes: int
    login_max_per_email_per_minute: int
    login_max_per_ip_per_minute: int
    signup_max_per_ip_per_hour: int
    otp_request_max_per_email_per_hour: int
    otp_request_max_per_ip_per_hour: int
    otp_verify_max_per_email_per_15m: int
    reset_max_per_email_per_hour: int
    reset_max_per_ip_per_hour: int
    otp_ttl_minutes: int
    reset_ttl_minutes: int
    otp_max_attempts: int
    realtime_poll_seconds: float
    realtime_heartbeat_seconds: int


def load_settings() -> Settings:
    database_url = _use_psycopg(_normalise_sqlite_url(
        os.getenv("DATABASE_URL", DEFAULT_DATABASE_URL).strip() or DEFAULT_DATABASE_URL
    ))
    secret_key = os.getenv("SECRET_KEY", "").strip()
    if not secret_key:
        raise RuntimeError(
            "SECRET_KEY is not set. Copy backend/.env.example to backend/.env and set a "
            "long random value, e.g. python -c \"import secrets; print(secrets.token_urlsafe(48))\"."
        )
    if len(secret_key) < 32:
        raise RuntimeError("SECRET_KEY must be at least 32 characters long.")

    raw_origins = os.getenv("CORS_ORIGINS")
    origins = (
        DEFAULT_CORS_ORIGINS
        if raw_origins is None
        else tuple(x.strip() for x in raw_origins.split(",") if x.strip())
    )

    raw_ext = os.getenv("ALLOWED_UPLOAD_EXT")
    allowed_ext = (
        frozenset(x.strip().lower().lstrip(".") for x in raw_ext.split(",") if x.strip())
        if raw_ext is not None
        else DEFAULT_ALLOWED_UPLOAD_EXT
    )

    def _dir_env(name: str, default: Path) -> Path:
        p = Path(os.getenv(name, str(default)).strip())
        return p if p.is_absolute() else (BASE_DIR / p).resolve()

    app_env = os.getenv("APP_ENV", "development").strip().lower()
    email_provider = os.getenv("EMAIL_PROVIDER", "none").strip().lower()
    if email_provider not in ("none", "local", "resend"):
        raise RuntimeError("EMAIL_PROVIDER must be 'none', 'local' or 'resend'.")
    if email_provider == "local" and app_env == "production":
        raise RuntimeError("EMAIL_PROVIDER=local is not allowed when APP_ENV=production.")

    storage_backend = os.getenv("STORAGE_BACKEND", "local").strip().lower()
    s3_bucket = os.getenv("S3_BUCKET", "").strip()
    if storage_backend not in ("local", "s3") or (storage_backend == "s3" and not s3_bucket):
        raise RuntimeError("STORAGE_BACKEND must be 'local', or 's3' with S3_BUCKET set.")

    return Settings(
        user_storage_limit_mb=int(os.getenv("USER_STORAGE_LIMIT_MB", "200")),
        signed_url_seconds=int(os.getenv("SIGNED_URL_SECONDS", "600")),
        public_api_url=os.getenv("PUBLIC_API_URL", "").strip(),
        storage_backend=storage_backend,
        s3_bucket=s3_bucket,
        s3_endpoint_url=os.getenv("S3_ENDPOINT_URL", "").strip(),
        s3_region=os.getenv("S3_REGION", "us-east-1").strip(),
        database_url=database_url,
        secret_key=secret_key,
        access_token_minutes=_int_env("ACCESS_TOKEN_MINUTES", 60),
        cors_origins=origins,
        upload_dir=_dir_env("UPLOAD_DIR", BASE_DIR / "uploads"),
        max_upload_mb=_int_env("MAX_UPLOAD_MB", 20),
        max_upload_files=_int_env("MAX_UPLOAD_FILES", 8),
        allowed_upload_ext=allowed_ext,
        app_env=app_env,
        frontend_url=os.getenv("FRONTEND_URL", "http://localhost:5500").strip().rstrip("/"),
        trust_proxy_headers=os.getenv("TRUST_PROXY_HEADERS", "false").strip().lower() in ("1", "true", "yes"),
        email_provider=email_provider,
        resend_api_key=os.getenv("RESEND_API_KEY", "").strip(),
        email_from=os.getenv("EMAIL_FROM", "").strip(),
        local_outbox_dir=_dir_env("LOCAL_OUTBOX_DIR", BASE_DIR / ".local_outbox"),
        whatsapp_access_token=os.getenv("WHATSAPP_ACCESS_TOKEN", "").strip(),
        whatsapp_phone_number_id=os.getenv("WHATSAPP_PHONE_NUMBER_ID", "").strip(),
        whatsapp_template_name=os.getenv("WHATSAPP_TEMPLATE_NAME", "verification_code").strip(),
        whatsapp_template_language=os.getenv("WHATSAPP_TEMPLATE_LANGUAGE", "en_US").strip(),
        whatsapp_api_version=os.getenv("WHATSAPP_API_VERSION", "v25.0").strip(),
        login_max_failures=_int_env("LOGIN_MAX_FAILURES", 5),
        login_lockout_minutes=_int_env("LOGIN_LOCKOUT_MINUTES", 15),
        login_max_per_email_per_minute=_int_env("LOGIN_MAX_PER_EMAIL_PER_MINUTE", 8),
        login_max_per_ip_per_minute=_int_env("LOGIN_MAX_PER_IP_PER_MINUTE", 30),
        signup_max_per_ip_per_hour=_int_env("SIGNUP_MAX_PER_IP_PER_HOUR", 10),
        otp_request_max_per_email_per_hour=_int_env("OTP_REQUEST_MAX_PER_EMAIL_PER_HOUR", 5),
        otp_request_max_per_ip_per_hour=_int_env("OTP_REQUEST_MAX_PER_IP_PER_HOUR", 20),
        otp_verify_max_per_email_per_15m=_int_env("OTP_VERIFY_MAX_PER_EMAIL_PER_15M", 8),
        reset_max_per_email_per_hour=_int_env("RESET_MAX_PER_EMAIL_PER_HOUR", 5),
        reset_max_per_ip_per_hour=_int_env("RESET_MAX_PER_IP_PER_HOUR", 20),
        otp_ttl_minutes=_int_env("OTP_TTL_MINUTES", 10),
        reset_ttl_minutes=_int_env("RESET_TTL_MINUTES", 30),
        otp_max_attempts=_int_env("OTP_MAX_ATTEMPTS", 5),
        realtime_poll_seconds=float(os.getenv("REALTIME_POLL_SECONDS", "0.5").strip()),
        realtime_heartbeat_seconds=_int_env("REALTIME_HEARTBEAT_SECONDS", 30),
    )


settings = load_settings()
