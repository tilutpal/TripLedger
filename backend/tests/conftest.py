import os
from pathlib import Path
from uuid import uuid4

root = Path(__file__).resolve().parents[2]
folder = root / ".local" / "tests" / uuid4().hex
pg_url = os.environ.get("TRIPLEDGER_TEST_POSTGRES", "")
if pg_url:
    from sqlalchemy import create_engine, inspect

    test_engine = create_engine(pg_url)
    if (
        test_engine.url.host != "127.0.0.1"
        or test_engine.url.database != "tripledger_test"
        or test_engine.url.drivername != "postgresql+psycopg"
        or test_engine.url.query
        or inspect(test_engine).get_table_names()
    ):
        raise RuntimeError(
            "Tests require an empty, dedicated loopback tripledger_test database"
        )
    test_engine.dispose()
os.environ.update(
    DATA_DIR=str(folder),
    DATABASE_URL=pg_url,
    REDIS_URL="",
    JWT_SECRET=uuid4().hex,
    COOKIE_SECURE="0",
    PUBLIC_MODE="0",
    MAIL_MODE="local",
    APP_ORIGINS="http://localhost:5173",
)

import pytest
from alembic import command
from alembic.config import Config
from app.main import app
from app.runtime import values
from fastapi.testclient import TestClient


@pytest.fixture(scope="session", autouse=True)
def schema():
    from test_restore import exercise_restore

    cfg = Config(str(root / "backend" / "alembic.ini"))
    command.upgrade(cfg, "head")
    command.check(cfg)
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    exercise_restore()
    yield
    backup_target = os.getenv("TRIPLEDGER_BACKUP_CHECK")
    if pg_url and backup_target:
        from backup import snapshot

        snapshot(pg_url, folder, Path(backup_target))


@pytest.fixture
def people():
    values.clear()
    clients = []
    for name in ("Alex", "Lin", "Rae"):
        c = TestClient(app)
        c.auth_data = {"email": uuid4().hex + "@example.com", "password": uuid4().hex}
        res = c.post("/api/auth/register", json={**c.auth_data, "name": name})
        assert res.status_code == 201, res.text
        c.uid = res.json()["id"]
        clients.append(c)
    yield clients
    for c in clients:
        c.close()


@pytest.fixture
def trip(people):
    owner, other, _ = people
    data = {
        "name": "Hills",
        "description": "",
        "destinations": "Valley",
        "start": "2027-01-01",
        "end": "2027-01-03",
        "budget": 12000,
        "currency": "INR",
    }
    res = owner.post("/api/trips", json=data)
    assert res.status_code == 201, res.text
    path = "/api/trips/" + str(res.json()["id"])
    token = owner.post(path + "/invites").json()
    assert other.post("/api/join", json=token).is_success
    assert people[2].post("/api/join", json=token).status_code == 404
    return path
