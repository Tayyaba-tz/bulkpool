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

    raw_minutes = os.getenv("ACCESS_TOKEN_MINUTES", "60").strip()
    try:
        access_token_minutes = int(raw_minutes)
    except ValueError as exc:
        raise RuntimeError("ACCESS_TOKEN_MINUTES must be a positive integer.") from exc
    if access_token_minutes <= 0:
        raise RuntimeError("ACCESS_TOKEN_MINUTES must be a positive integer.")

    raw_origins = os.getenv("CORS_ORIGINS")
    if raw_origins is None:
        origins = DEFAULT_CORS_ORIGINS
    else:
        origins = tuple(x.strip() for x in raw_origins.split(",") if x.strip())

    raw_max_mb = os.getenv("MAX_UPLOAD_MB", "20").strip()
    raw_max_files = os.getenv("MAX_UPLOAD_FILES", "8").strip()
    try:
        max_upload_mb = int(raw_max_mb)
        max_upload_files = int(raw_max_files)
    except ValueError as exc:
        raise RuntimeError("MAX_UPLOAD_MB and MAX_UPLOAD_FILES must be positive integers.") from exc
    if max_upload_mb <= 0 or max_upload_files <= 0:
        raise RuntimeError("MAX_UPLOAD_MB and MAX_UPLOAD_FILES must be positive integers.")

    raw_ext = os.getenv("ALLOWED_UPLOAD_EXT")
    allowed_ext = (
        frozenset(x.strip().lower().lstrip(".") for x in raw_ext.split(",") if x.strip())
        if raw_ext is not None
        else DEFAULT_ALLOWED_UPLOAD_EXT
    )
    upload_dir = Path(os.getenv("UPLOAD_DIR", str(BASE_DIR / "uploads")).strip())
    if not upload_dir.is_absolute():
        upload_dir = (BASE_DIR / upload_dir).resolve()

    return Settings(
        database_url=database_url,
        secret_key=secret_key,
        access_token_minutes=access_token_minutes,
        cors_origins=origins,
        upload_dir=upload_dir,
        max_upload_mb=max_upload_mb,
        max_upload_files=max_upload_files,
        allowed_upload_ext=allowed_ext,
    )


settings = load_settings()
