import os
from pathlib import Path
from uuid import uuid4

root = Path(__file__).resolve().parents[2]
folder = root / ".local" / "tests" / uuid4().hex
os.environ.update(
    DATA_DIR=str(folder),
    DATABASE_URL="",
    REDIS_URL="",
    JWT_SECRET="",
    COOKIE_SECURE="0",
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
    cfg = Config(str(root / "backend" / "alembic.ini"))
    command.upgrade(cfg, "head")
    command.check(cfg)
    yield
    command.downgrade(cfg, "base")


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
