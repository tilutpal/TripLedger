from datetime import timedelta
from email import message_from_bytes, policy
from io import BytesIO
from uuid import uuid4

import pytest
from app import config
from app.db import Sessions
from app.main import app
from app.models import AccountToken, now
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import select
from starlette.websockets import WebSocketDisconnect


def code(kind):
    file = max((config.DATA / "mail").glob("*-" + kind + "-*.eml"))
    return (
        message_from_bytes(file.read_bytes(), policy=policy.default)
        .get_content()
        .split("\n\n")[1]
        .strip()
    )


def test_verify_then_email_invitation(trip, people, monkeypatch):
    a, b, c = people
    monkeypatch.setattr(config, "PUBLIC", True)
    assert c.get("/api/trips").status_code == 403
    assert a.post("/api/auth/verification").status_code == 202
    value = code("verify")
    assert b.post("/api/auth/verify", json={"code": value}).status_code == 400
    assert a.post("/api/auth/verify", json={"code": value}).json()["verified"]
    assert a.post("/api/auth/verify", json={"code": value}).status_code == 400
    assert a.post(trip + "/invites", json={"email": c.auth_data["email"]}).json() == {
        "queued": True
    }
    token = code("invite")
    assert a.post("/api/join", json={"token": token}).status_code == 403
    assert c.post("/api/join", json={"token": token}).status_code == 403
    assert c.post("/api/auth/verification").is_success
    assert c.post("/api/auth/verify", json={"code": code("verify")}).is_success
    assert c.post("/api/join", json={"token": token}).is_success


def test_reset_expiration_and_revocation(people):
    a = people[0]
    with TestClient(app) as anon:
        fake = anon.post("/api/auth/forgot", json={"email": "no-one@example.com"})
        payload = {"email": a.auth_data["email"]}
        sent = anon.post("/api/auth/forgot", json=payload)
        assert (
            fake.status_code == sent.status_code == 202 and fake.json() == sent.json()
        )
        old = code("reset")
        with Sessions.begin() as db:
            record = db.scalar(
                select(AccountToken).filter_by(user_id=a.uid, kind="reset")
            )
            assert record.digest != old
            record.expires = now() - timedelta(seconds=10)
        request = {"code": old, "new_password": uuid4().hex}
        assert anon.post("/api/auth/reset", json=request).status_code == 400
        anon.post("/api/auth/forgot", json=payload)
        request["code"] = code("reset")
        assert anon.post("/api/auth/reset", json=request).is_success
        assert anon.post("/api/auth/reset", json=request).status_code == 400
        assert a.post("/api/auth/refresh").status_code == 401
        assert a.get("/api/auth/me").status_code == 401
        assert a.post("/api/auth/login", json=a.auth_data).status_code == 401
        assert a.post(
            "/api/auth/login", json={**payload, "password": request["new_password"]}
        ).is_success


def test_password_change_requires_password(people):
    a = people[0]
    with TestClient(app) as second:
        assert second.post("/api/auth/login", json=a.auth_data).is_success
        payload = {"current_password": "incorrect", "new_password": uuid4().hex}
        assert a.post("/api/auth/password", json=payload).status_code == 403
        payload["current_password"] = a.auth_data["password"]
        assert a.post("/api/auth/password", json=payload).is_success
        assert a.get("/api/auth/me").is_success
        assert second.get("/api/auth/me").status_code == 401
        assert second.post("/api/auth/refresh").status_code == 401


def test_leave_remove_rejoin_preserves_ledger(trip, people):
    a, b, _ = people
    data = {
        "key": str(uuid4()),
        "title": "Room",
        "amount": 2001,
        "date": "2027-01-01",
        "payer": a.uid,
        "category": "Accommodation",
        "method": "equal",
        "participants": {a.uid: 1, b.uid: 1},
    }
    assert a.post(trip + "/expenses", json=data).is_success
    pending = a.post(trip + "/invites").json()
    assert b.delete(trip + f"/members/{a.uid}").status_code == 409
    assert a.delete(trip + f"/members/{b.uid}").is_success
    assert b.get(trip).status_code == 404
    assert not b.get("/api/trips").json()
    assert not b.get("/api/notifications").json()
    assert b.post(trip + "/messages", json={"body": "hi"}).status_code == 404
    assert (
        a.post(trip + "/expenses", json={**data, "key": str(uuid4())}).status_code
        == 422
    )
    assert a.get(trip).json()["suggestions"][0]["amount"] == 1000
    bill = a.get(trip + "/expenses").json()[0]
    assert a.put(
        trip + "/expenses/" + str(bill["id"]),
        json={
            **data,
            "title": "Room corrected",
            "key": str(uuid4()),
            "version": bill["version"],
        },
    ).is_success
    assert b.post("/api/join", json=pending).status_code == 404
    assert b.post("/api/join", json=a.post(trip + "/invites").json()).is_success
    assert b.get(trip).json()["total"] == 2001
    assert b.delete(trip + f"/members/{b.uid}").is_success
    assert b.get(trip).status_code == 404


def test_transfer_and_close(trip, people):
    a, b, _ = people
    password = {"current_password": a.auth_data["password"]}
    assert a.post("/api/auth/close", json=password).status_code == 409
    assert a.post(trip + "/messages", json={"body": "private"}).is_success
    assert b.post(trip + f"/owner/{a.uid}").status_code == 403
    assert a.post(trip + f"/owner/{b.uid}").is_success
    assert b.get(trip).json()["role"] == "owner"
    assert a.post("/api/auth/close", json=password).is_success
    assert a.post("/api/auth/login", json=a.auth_data).status_code == 401
    assert b.get(trip + "/messages").json() == []
    member = next(m for m in b.get(trip).json()["members"] if m["id"] == a.uid)
    assert not member["active"] and member["name"].startswith("Former traveler")


def test_removal_ends_active_socket(trip, people):
    a, b, _ = people
    with b.websocket_connect(
        trip + "/events", headers={"origin": "http://localhost:5173"}
    ) as socket:
        assert socket.receive_json()["event"] == "refresh"
        assert a.delete(trip + f"/members/{b.uid}").is_success
        with pytest.raises(WebSocketDisconnect) as gone:
            socket.receive_json()
        assert gone.value.code == 4403


def test_closure_removes_personal_media_and_retains_shared_receipt(trip, people):
    a, b, _ = people
    expense = a.post(
        trip + "/expenses",
        json={
            "key": str(uuid4()),
            "title": "Lunch",
            "date": "2027-01-01",
            "category": "Food",
            "payer": a.uid,
            "amount": 301,
            "method": "equal",
            "participants": {a.uid: 1, b.uid: 1},
        },
    ).json()
    buffer = BytesIO()
    Image.new("RGB", (32, 32), "orange").save(buffer, "PNG")
    files = {"file": ("trip.png", buffer.getvalue(), "image/png")}
    urls = {}
    for purpose in ["gallery", "cover", "receipt"]:
        fields = {"purpose": purpose}
        if purpose == "receipt":
            fields["expense_id"] = str(expense["id"])
        row = a.post(trip + "/media", files=files, data=fields).json()
        urls[purpose] = trip + "/media/" + str(row["id"])
        assert b.get(urls[purpose]).is_success
    assert a.post(trip + "/state/complete").is_success
    assert b.get(trip + "/summary").json()["photos"] == 1
    assert a.post(trip + f"/owner/{b.uid}").is_success
    assert a.post(
        "/api/auth/close", json={"current_password": a.auth_data["password"]}
    ).is_success
    assert b.get(urls["cover"]).status_code == 404
    assert b.get(urls["gallery"]).status_code == 404
    assert b.get(urls["receipt"]).is_success
    report = b.get(trip + "/summary").json()
    assert report["photos"] == 0 and not report["memories"]
    assert report["total"] == 301 and report["suggestions"][0]["amount"] == 150
