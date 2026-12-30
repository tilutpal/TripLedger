from datetime import UTC, datetime
from io import BytesIO

import jwt
import pytest
from app.config import KEY
from app.db import engine
from app.main import app
from app.models import Base
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import create_engine, text
from transfer import copy_records


def test_transfer_requires_empty_target(trip, people):
    assert people[0].post("/api/auth/verification").is_success
    target = create_engine("sqlite://")
    Base.metadata.create_all(target)
    with engine.connect() as src, target.begin() as dst:
        dst.exec_driver_sql("PRAGMA foreign_keys=ON")
        dst.exec_driver_sql("CREATE TABLE alembic_version (version_num VARCHAR(32))")
        dst.execute(
            text("INSERT INTO alembic_version VALUES(:rev)"),
            {"rev": src.scalar(text("SELECT version_num FROM alembic_version"))},
        )
        copy_records(src, dst)
        assert dst.scalar(text("SELECT count(*) FROM members")) >= 2
        assert dst.scalar(text("SELECT count(*) FROM sessions")) == 0
        assert dst.scalar(text("SELECT count(*) FROM invitations")) == 0
        assert src.scalar(text("SELECT count(*) FROM account_tokens")) > 0
        assert dst.scalar(text("SELECT count(*) FROM account_tokens")) == 0
        with pytest.raises(ValueError, match="empty"):
            copy_records(src, dst)


def test_rotated_and_expired_tokens(people):
    a = people[0]
    first_refresh = a.cookies.get("refresh")
    assert a.post("/api/auth/refresh").is_success
    with TestClient(app) as other:
        other.cookies.set("refresh", first_refresh)
        assert other.post("/api/auth/refresh").status_code == 401
        claims = jwt.decode(a.cookies.get("access"), KEY, algorithms=["HS256"])
        claims["exp"] = datetime.now(UTC).timestamp() - 60
        other.cookies.set("access", jwt.encode(claims, KEY, algorithm="HS256"))
        assert other.get("/api/auth/me").status_code == 401


def test_cross_trip_ids(trip, people):
    a, b, c = people
    second = a.post(
        "/api/trips",
        json={
            "name": "Other",
            "destinations": "Elsewhere",
            "start": "2027-08-01",
            "end": "2027-08-01",
            "budget": 123,
            "currency": "EUR",
        },
    ).json()
    base = "/api/trips/" + str(second["id"])
    msg = b.post(trip + "/messages", json={"body": "Private"}).json()
    assert a.delete(base + "/messages/" + str(msg["id"])).status_code == 404
    assert a.get(base + "/messages").json() == []
    assert b.get(base).status_code == 404
    assert c.get(trip + "/items?day_id=1").status_code == 404
    assert a.get("/api/notifications").is_success


def test_exif_removed_and_size_limited(trip, people):
    image = Image.new("RGB", (20, 20), "blue")
    exif = Image.Exif()
    exif[270] = "private tag"
    buf = BytesIO()
    image.save(buf, "JPEG", exif=exif)
    path = trip + "/media"
    a, b, _ = people
    data = {"file": ("photo.jpg", buf.getvalue(), "image/jpeg")}
    assert b.post(path, files=data, data={"purpose": "cover"}).status_code == 403
    file_id = a.post(path, files=data, data={"purpose": "cover"}).json()["id"]
    assert b.get(trip).json()["cover"] == file_id
    assert not Image.open(BytesIO(b.get(path + "/" + str(file_id)).content)).getexif()
    assert (
        a.post(
            path, files={"file": ("large.jpg", bytes(8 * 1024**2 + 1), "image/jpeg")}
        ).status_code
        == 413
    )


def test_rate_limit(people):
    a = people[0]
    for _ in range(15):
        assert a.post("/api/auth/login", json={}).status_code == 422
        assert a.post("/api/join", json={"token": "x" * 43}).status_code == 404
    assert a.post("/api/join", json={"token": "x" * 43}).status_code == 429
