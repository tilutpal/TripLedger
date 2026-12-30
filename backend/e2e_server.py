"""The browser suite gets a private, disposable SQLite database per run."""

import os
from pathlib import Path
from uuid import uuid4

import uvicorn
from alembic import command
from alembic.config import Config

if __name__ == "__main__":
    folder = Path(__file__).resolve().parents[1] / ".local" / "browser" / uuid4().hex
    os.environ.update(
        DATA_DIR=str(folder),
        DATABASE_URL="",
        REDIS_URL="",
        JWT_SECRET="",
        COOKIE_SECURE="0",
        PUBLIC_MODE="0",
        MAIL_MODE="local",
        APP_ORIGINS="http://127.0.0.1:5191",
    )
    command.upgrade(Config("alembic.ini"), "head")
    uvicorn.run("app.main:app", host="127.0.0.1", port=8191, log_level="warning")
