from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from uuid import uuid4

import av
import fakeredis
import pytest
from app import runtime
from app.ledger import allocate, match
from app.main import app
from app.reports import money
from app.storage import store
from fastapi import HTTPException
from fastapi.testclient import TestClient
from PIL import Image
from starlette.websockets import WebSocketDisconnect


def test_auth(people):
    a = people[0]
    assert "password" not in a.get("/api/auth/me").text
    assert a.put("/api/auth/me", json={"name": "Max"}).json()["name"] == "Max"
    old = a.cookies.get("access")
    assert a.post("/api/auth/refresh").is_success
    assert a.cookies.get("access") != old
    with TestClient(app) as anon:
        anon.cookies.set("access", old)
        assert anon.get("/api/auth/me").status_code == 401
    assert a.post("/api/auth/logout").is_success
    assert a.get("/api/trips").status_code == 401
    assert a.post("/api/auth/login", json=a.auth_data).is_success
    assert (
        a.post(
            "/api/auth/logout", headers={"origin": "https://example.org"}
        ).status_code
        == 403
    )
    assert (
        a.post(
            "/api/auth/login", json={**a.auth_data, "password": "wrong password"}
        ).status_code
        == 401
    )
    assert (
        "password-value"
        not in a.post("/api/auth/login", json={"password": "password-value"}).text
    )


def test_members(trip, people):
    a, b, c = people
    for path in [
        "",
        "/messages",
        "/expenses",
        "/settlements",
        "/summary",
        "/media",
        "/report.pdf",
    ]:
        assert c.get(trip + path).status_code == 404
    assert b.post(trip + "/invites").status_code == 403
    assert a.put(trip + f"/members/{b.uid}/admin").is_success
    assert b.post(trip + "/invites").is_success
    assert b.put(trip + f"/members/{a.uid}/member").status_code == 403
    assert a.post(trip + "/state/archive").status_code == 409
    assert a.post(trip + "/state/complete").is_success
    assert a.post(trip + "/state/archive").is_success
    assert a.post(trip + "/messages", json={"body": "no"}).status_code == 409
    assert a.post(trip + "/state/restore").is_success


def test_items(trip, people):
    a, b, c = people
    detail = a.get(trip).json()
    assert len(detail["days"]) == 3
    data = {
        "title": "Hike",
        "kind": "Activity",
        "day_id": detail["days"][0]["id"],
        "start": "10:00",
        "end": "11:00",
        "estimate": 120,
    }
    path = trip + "/items"
    assert a.post(path, json={**data, "link": "javascript:alert(1)"}).status_code == 422
    first = a.post(path, json=data).json()
    second = b.post(path, json=data).json()
    assert b.post(path + f"/{second['id']}/move/up").is_success
    assert (
        a.get(path, params={"day_id": data["day_id"]}).json()[0]["id"] == second["id"]
    )
    item = path + "/" + str(first["id"])
    assert c.put(item, json=data).status_code == 404
    assert b.put(item, json={**data, "status": "Completed"}).json()["editor"] == b.uid
    assert a.delete(item).is_success
    assert a.get(trip).json()["estimate"] == 120


def test_integer_invariants():
    for units in [1, 2, 10, 1001, 1000000000000]:
        for n in range(1, 30):
            shares = allocate(units, "equal", dict.fromkeys(range(n), 1))
            assert sum(shares.values()) == units
            assert max(shares.values()) - min(shares.values()) <= 1
            shares[0] -= units
            for move in match(shares):
                shares[move["sender"]] += move["amount"]
                shares[move["recipient"]] -= move["amount"]
            assert not any(shares.values())
    assert allocate(3, "percentage", {2: 5000, 1: 5000}) == {1: 2, 2: 1}
    assert money(150, "JPY") == "JPY 150"
    assert money(-1, "KWD") == "KWD -0.001"
    with pytest.raises(HTTPException):
        allocate(10, "exact", {1: 8})
    with pytest.raises(HTTPException):
        match({1: 5})


def bill(a, b):
    return {
        "key": str(uuid4()),
        "title": "Lunch",
        "amount": 101,
        "date": "2027-01-01",
        "payer": a.uid,
        "category": "Food",
        "method": "equal",
        "participants": {a.uid: 1, b.uid: 1},
    }


def test_money(trip, people):
    a, b, c = people
    path = trip + "/expenses"
    data = bill(a, b)
    assert a.post(path, json={**data, "amount": 1.1}).status_code == 422
    assert a.post(path, json={**data, "payer": c.uid}).status_code == 422
    assert a.post(path, json={**data, "method": "percentage"}).status_code == 422
    entry = a.post(path, json=data).json()
    assert a.post(path, json=data).json() == entry
    assert a.post(path, json={**data, "amount": 234}).status_code == 409
    assert entry["shares"][str(a.uid)] == 51
    edit = path + "/" + str(entry["id"])
    data.update(
        key=str(uuid4()), version=1, method="exact", participants={a.uid: 11, b.uid: 90}
    )
    assert b.put(edit, json=data).status_code == 403
    assert a.put(edit, json=data).is_success
    assert a.put(edit, json={**data, "key": str(uuid4())}).status_code == 409
    assert len(a.get(edit + "/history").json()) == 2
    move = a.get(trip).json()["suggestions"][0]
    assert move == {"sender": b.uid, "recipient": a.uid, "amount": 90}
    move["key"] = str(uuid4())
    assert b.post(trip + "/settlements", json=move).is_success
    assert b.post(trip + "/settlements", json=move).is_success
    assert (
        b.post(trip + "/settlements", json={**move, "key": str(uuid4())}).status_code
        == 409
    )
    assert not a.get(trip).json()["suggestions"]
    assert a.delete(edit + "?version=2").is_success
    assert a.get(trip).json()["suggestions"][0]["recipient"] == b.uid


def test_concurrent(trip, people):
    a, b, _ = people
    path = trip + "/expenses"
    payload = bill(a, b)

    def submit(data):
        with TestClient(app) as browser:
            browser.cookies.update(a.cookies)
            return browser.post(path, json=data)

    with ThreadPoolExecutor(5) as pool:
        results = list(
            pool.map(
                submit,
                [payload] * 4 + [{**payload, "key": str(uuid4())} for _ in range(4)],
            )
        )
    assert all(r.is_success for r in results)
    assert a.get(trip).json()["total"] == 505


def test_chat(trip, people):
    a, b, c = people
    path = trip + "/messages"
    msg = b.post(path, json={"body": "Hello!"}).json()
    assert a.get(trip).json()["unread"] == 1
    assert a.post(path + f"/{msg['id']}/read").is_success
    assert a.get(trip).json()["unread"] == 0
    assert c.post(path, json={"body": "no"}).status_code == 404
    headers = {"origin": "http://localhost:5173"}
    with (
        pytest.raises(WebSocketDisconnect),
        c.websocket_connect(trip + "/events", headers=headers),
    ):
        pass
    with a.websocket_connect(trip + "/events", headers=headers) as ws:
        assert ws.receive_json()["event"] == "refresh"
        new = a.post(path, json={"body": "Welcome"}).json()
        assert ws.receive_json()["event"] == "refresh"
        assert b.delete(path + "/" + str(new["id"])).status_code == 403
        assert b.get(path + "?before=" + str(new["id"])).json() == [msg]
        assert b.delete(path + "/" + str(msg["id"])).is_success


def test_gallery_report(trip, people):
    a, b, c = people
    path = trip + "/media"
    assert (
        b.post(path, files={"file": ("bad.jpg", b"data", "image/jpeg")}).status_code
        == 415
    )
    assert (
        b.post(path, files={"file": ("bad.mp4", b"fake", "video/mp4")}).status_code
        == 415
    )
    with pytest.raises(ValueError):
        store.path("../secret")
    img = BytesIO()
    Image.new("RGB", (16, 16), "red").save(img, "PNG")
    upload = a.post(
        path,
        files={"file": ("../../snap.png", img.getvalue(), "image/png")},
        data={"caption": "Morning"},
    )
    assert upload.is_success, upload.text
    key = path + "/" + str(upload.json()["id"])
    assert c.get(key).status_code == 404
    assert b.delete(key).status_code == 403
    assert b.get(key + "?thumb=true").headers["content-type"] == "image/jpeg"
    assert a.get(trip + "/summary").status_code == 409
    assert a.post(trip + "/state/complete").is_success
    assert b.get(trip + "/summary").json()["photos"] == 1
    data = bill(a, b)
    data.update(method="percentage", participants={a.uid: 7000, b.uid: 3000})
    assert b.post(trip + "/expenses", json=data).is_success
    assert b.get(trip + "/summary").json()["average"] == 51
    assert b.get(trip + "/report.pdf").content.startswith(b"%PDF")
    assert a.delete(key).is_success
    assert b.get(trip + "/summary").json()["photos"] == 0


def test_video(trip, people):
    out = BytesIO()
    with av.open(out, "w", format="webm") as container:
        stream = container.add_stream("libvpx", rate=24)
        stream.codec_context.width = stream.codec_context.height = 32
        stream.codec_context.pix_fmt = "yuv420p"
        frame = av.VideoFrame.from_image(Image.new("RGB", (32, 32), "red"))
        for packet in stream.encode(frame) + stream.encode():
            container.mux(packet)
    resp = people[0].post(
        trip + "/media", files={"file": ("tiny.webm", out.getvalue(), "video/webm")}
    )
    assert resp.is_success, resp.text
    assert (
        people[1].get(trip + "/media/" + str(resp.json()["id"])).headers["content-type"]
        == "video/webm"
    )


def test_shared_adapter(monkeypatch):
    monkeypatch.setattr(runtime, "client", fakeredis.FakeRedis(decode_responses=True))
    runtime.store("trip:0", "abc", 60)
    assert runtime.read("trip:0") == "abc"
    with TestClient(app):

        class Req:
            client = None

        runtime.limit(Req(), "test", 1)
        with pytest.raises(HTTPException):
            runtime.limit(Req(), "test", 1)


def test_page_query_count_and_pagination(trip, people):
    from app.db import engine
    from sqlalchemy import event

    a, b, _ = people
    path = trip + "/expenses"
    for _ in range(26):
        assert a.post(path, json=bill(a, b)).is_success
    selects = []

    def track(conn, cursor, statement, *args):
        if statement.lstrip().upper().startswith("SELECT"):
            selects.append(statement)

    event.listen(engine, "before_cursor_execute", track)
    try:
        first = a.get(path).json()
    finally:
        event.remove(engine, "before_cursor_execute", track)
    assert len(first) == 25 and len(selects) <= 8
    assert all(sum(e["shares"].values()) == e["amount"] for e in first)
    assert len(a.get(path + "?offset=25").json()) == 1
