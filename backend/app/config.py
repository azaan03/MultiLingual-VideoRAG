"""Centralized environment-driven configuration for the FastAPI backend."""

import os
import sys
from pathlib import Path

from dotenv import load_dotenv

# Ensure the project root (containing main.py, core/, utils/) is importable
PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

# Load root .env first, then optional backend/.env
load_dotenv(PROJECT_ROOT / ".env")
load_dotenv(PROJECT_ROOT / "backend" / ".env")

# Normalize Render/Heroku postgres:// or plain postgresql:// URLs for SQLAlchemy + psycopg2
def normalize_database_url(url: str) -> str:
    cleaned = (url or "").strip()
    if cleaned.startswith("postgres://"):
        return "postgresql+psycopg2://" + cleaned[len("postgres://"):]
    if cleaned.startswith("postgresql://"):
        return "postgresql+psycopg2://" + cleaned[len("postgresql://"):]
    return cleaned


DATABASE_URL = normalize_database_url(
    os.getenv(
        "DATABASE_URL",
        "postgresql+psycopg2://postgres:postgres@localhost:5432/multilingual_video_rag",
    )
)

_DEFAULT_DEV_JWT_SECRET = "change-me-in-production-min-32-chars-secret"
JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", _DEFAULT_DEV_JWT_SECRET)
if os.getenv("RENDER", "").lower() == "true" and JWT_SECRET_KEY == _DEFAULT_DEV_JWT_SECRET:
    raise RuntimeError("JWT_SECRET_KEY must be set via environment variables on Render.")

JWT_ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", str(60 * 24)))
REMEMBER_ME_EXPIRE_MINUTES = int(os.getenv("REMEMBER_ME_EXPIRE_MINUTES", str(60 * 24 * 7)))

CORS_ORIGINS = [
    origin.strip()
    for origin in os.getenv(
        "CORS_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173",
    ).split(",")
    if origin.strip()
]
_render_external_url = os.getenv("RENDER_EXTERNAL_URL", "").strip().rstrip("/")
if _render_external_url and _render_external_url not in CORS_ORIGINS:
    CORS_ORIGINS.append(_render_external_url)

UPLOAD_ROOT = Path(os.getenv("UPLOAD_DIR", str(PROJECT_ROOT / "uploads")))
MEDIA_UPLOAD_DIR = UPLOAD_ROOT / "media"
TRANSCRIPT_DIR = UPLOAD_ROOT / "transcripts"
MEDIA_UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
TRANSCRIPT_DIR.mkdir(parents=True, exist_ok=True)

MAX_UPLOAD_SIZE_MB = int(os.getenv("MAX_UPLOAD_SIZE_MB", "200"))
MAX_UPLOAD_SIZE_BYTES = MAX_UPLOAD_SIZE_MB * 1024 * 1024

ALLOWED_MEDIA_EXTENSIONS = {
    ".mp4", ".mkv", ".mov", ".avi", ".webm",
    ".mp3", ".wav", ".m4a", ".ogg", ".flac",
}

RATE_LIMIT_ENABLED = os.getenv("RATE_LIMIT_ENABLED", "true").lower() == "true"
RATE_LIMIT_PER_MINUTE = int(os.getenv("RATE_LIMIT_PER_MINUTE", "120"))
AUTH_RATE_LIMIT_PER_MINUTE = int(os.getenv("AUTH_RATE_LIMIT_PER_MINUTE", "25"))

# SMTP email settings (used for signup OTP & password reset links)
SMTP_HOST = os.getenv("SMTP_HOST", "").strip()
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER = os.getenv("SMTP_USER", "").strip()
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "").strip()
SMTP_FROM = os.getenv("SMTP_FROM", SMTP_USER).strip()
FRONTEND_URL = (
    os.getenv("FRONTEND_URL")
    or os.getenv("RENDER_EXTERNAL_URL")
    or "http://127.0.0.1:8000"
).strip().rstrip("/")
OTP_EXPIRE_MINUTES = int(os.getenv("OTP_EXPIRE_MINUTES", "10"))
RESET_TOKEN_EXPIRE_MINUTES = int(os.getenv("RESET_TOKEN_EXPIRE_MINUTES", "30"))
