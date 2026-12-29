import asyncio

from fastapi import (
    APIRouter,
    HTTPException,
    Query,
    Request,
    WebSocket,
    WebSocketDisconnect,
)
from pydantic import Field
from sqlalchemy import select
from starlette.concurrency import run_in_threadpool

from .auth import Me, Model, authenticate
from .config import ORIGINS
from .db import DB, Sessions, access, check, resource
from .models import Audit, Message
from .runtime import limit, notify, read

router = APIRouter(prefix="/api/trips/{tid}", tags=["Chat"])


class Text(Model):
    body: str = Field(min_length=1, max_length=2000)


@router.get("/messages")
def messages(tid: int, db: DB, me: Me, before: int = Query(2147483647, gt=0)):
    access(db, tid, me.id)
    return list(
        reversed(
            db.scalars(
                select(Message)
                .filter_by(trip_id=tid)
                .where(Message.id < before)
                .order_by(Message.id.desc())
                .limit(40)
            ).all()
        )
    )


@router.post("/messages", status_code=201)
def send(tid: int, data: Text, req: Request, db: DB, me: Me):
    limit(req, "chat", 90)
    access(db, tid, me.id, write=True)
    msg = Message(trip_id=tid, user_id=me.id, body=data.body)
    db.add(msg)
    db.flush()
    notify(db, tid)
    return msg


@router.post("/messages/{mid}/read")
def seen(tid: int, mid: int, db: DB, me: Me):
    _, m = access(db, tid, me.id, write=True, archive=True)
    msg = resource(db, Message, tid, mid)
    m.read_to = max(m.read_to, msg.id)
    return {"ok": True}


@router.delete("/messages/{mid}")
def remove(tid: int, mid: int, db: DB, me: Me):
    _, m = access(db, tid, me.id, write=True)
    msg = resource(db, Message, tid, mid)
    check(msg.user_id == me.id or m.role != "member")
    db.delete(msg)
    db.add(Audit(trip_id=tid, user_id=me.id, action="deleted a message", target=mid))
    notify(db, tid)
    return {"ok": True}


def allowed(tid, token):
    with Sessions() as db:
        session = authenticate(db, token)
        access(db, tid, session.user_id)


@router.websocket("/events")
async def events(socket: WebSocket, tid: int):
    token = socket.cookies.get("access")
    try:
        check(socket.headers.get("origin") in ORIGINS)
        await run_in_threadpool(allowed, tid, token)
        await socket.accept()
        last = False
        ticks = 0
        while True:
            version = await run_in_threadpool(read, f"trip:{tid}")
            if last != version or ticks >= 30:
                await run_in_threadpool(allowed, tid, token)
                await socket.send_json(
                    {"event": "refresh" if last != version else "ping"}
                )
                last = version
                ticks = 0
            ticks += 1
            await asyncio.sleep(0.35)
    except HTTPException:
        await socket.close(code=4401)
    except (WebSocketDisconnect, OSError):
        pass
