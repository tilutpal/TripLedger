import os
import secrets
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")
DATA = Path(os.getenv("DATA_DIR", ROOT / ".local")).resolve()
DATA.mkdir(parents=True, exist_ok=True)
URL = os.getenv("DATABASE_URL") or f"sqlite:///{(DATA / 'ledger.sqlite').as_posix()}"
REDIS = os.getenv("REDIS_URL")
ORIGINS = os.getenv(
    "APP_ORIGINS", "http://127.0.0.1:5173,http://localhost:5173,http://127.0.0.1:8000"
).split(",")
SECURE = os.getenv("COOKIE_SECURE", "0") == "1"
KEY = os.getenv("JWT_SECRET")
if not KEY:
    if SECURE or not URL.startswith("sqlite"):
        raise RuntimeError(
            "Set JWT_SECRET to a random secret of at least 32 characters"
        )
    keyfile = DATA / "signing.key"
    if not keyfile.exists():
        keyfile.write_text(secrets.token_hex(48))
        keyfile.chmod(0o600)
    KEY = keyfile.read_text().strip()
if len(KEY) < 32:
    raise RuntimeError("JWT_SECRET is too short")

PUBLIC = os.getenv("PUBLIC_MODE", "0") == "1"
MAIL_MODE = os.getenv("MAIL_MODE", "local")
SMTP_HOST = os.getenv("SMTP_HOST", "")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER = os.getenv("SMTP_USER", "")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
MAIL_FROM = os.getenv("MAIL_FROM", "")


def validate_config():
    from urllib.parse import urlsplit

    if MAIL_MODE not in {"local", "smtp"}:
        raise RuntimeError("Set MAIL_MODE to local or smtp")
    if MAIL_MODE == "smtp" and not all(
        (SMTP_HOST, SMTP_USER, SMTP_PASSWORD, MAIL_FROM)
    ):
        raise RuntimeError("SMTP configuration is incomplete")
    if PUBLIC:
        if (
            not SECURE
            or not REDIS
            or not URL.startswith("postgresql+psycopg://")
            or MAIL_MODE != "smtp"
        ):
            raise RuntimeError(
                "Public mode requires Secure cookies, PostgreSQL, Redis and SMTP"
            )
        for origin in ORIGINS:
            site = urlsplit(origin)
            if (
                site.scheme != "https"
                or not site.hostname
                or site.hostname in {"localhost", "127.0.0.1", "::1"}
                or "*" in origin
                or site.username
                or site.path
                or site.fragment
                or site.query
            ):
                raise RuntimeError(
                    "Set exact HTTPS public origins without a trailing slash"
                )


validate_config()
