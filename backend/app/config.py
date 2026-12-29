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
