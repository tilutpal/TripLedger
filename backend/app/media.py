from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Form, Query, Request, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import select

from .activity import changed
from .auth import Me
from .db import DB, access, check, resource
from .models import Expense, Media
from .runtime import client, limit
from .storage import sanitize, store, thumbnail
from .worker import STREAM

router = APIRouter(prefix="/api/trips/{tid}/media", tags=["Private media"])


def discard(db, media):
    key = media.filename
    db.delete(media)
    db.info.setdefault("committed", []).append(lambda: store.delete(key))


def info(row):
    return {
        "id": row.id,
        "caption": row.caption,
        "user_id": row.user_id,
        "mime": row.mime,
        "created": row.created,
        "purpose": row.purpose,
    }


@router.post("", status_code=201)
def upload(
    tid: int,
    file: UploadFile,
    db: DB,
    me: Me,
    req: Request,
    tasks: BackgroundTasks,
    purpose: Literal["gallery", "cover", "receipt"] = Form("gallery"),
    caption: str = Form("", max_length=240),
    expense_id: int | None = Form(None),
):
    limit(req, "upload", 30)
    t, m = access(db, tid, me.id, admin=purpose == "cover", write=True)
    if purpose == "receipt":
        check(expense_id, "Expense required", 422)
        e = resource(db, Expense, tid, expense_id)
        check(not e.deleted and (e.creator == me.id or m.role != "member"))
    else:
        check(expense_id is None, "Unexpected expense", 422)
    key, mime, contents = sanitize(file, purpose != "gallery")
    if purpose != "gallery":
        old = db.scalar(
            select(Media).filter_by(trip_id=tid, purpose=purpose, expense_id=expense_id)
        )
        if old:
            discard(db, old)
            db.flush()
    db.info.setdefault("rollback", []).append(lambda: store.delete(key))
    store.save(key, contents)
    row = Media(
        trip_id=tid,
        user_id=me.id,
        purpose=purpose,
        caption=caption,
        expense_id=expense_id,
        filename=key,
        mime=mime,
    )
    db.add(row)
    db.flush()
    changed(
        db,
        t,
        me,
        "uploaded " + ("a memory" if purpose == "gallery" else "a " + purpose),
        row.id,
    )
    if client:
        tasks.add_task(client.xadd, STREAM, {"key": key})
    else:
        tasks.add_task(thumbnail, key)
    return info(row)


@router.get("")
def gallery(tid: int, db: DB, me: Me, offset: int = Query(0, ge=0)):
    access(db, tid, me.id)
    return [
        info(row)
        for row in db.scalars(
            select(Media)
            .filter_by(trip_id=tid, purpose="gallery")
            .order_by(Media.id.desc())
            .limit(24)
            .offset(offset)
        )
    ]


@router.get("/{mid}")
def get_file(
    tid: int, mid: int, db: DB, me: Me, download: bool = False, thumb: bool = False
):
    access(db, tid, me.id)
    row = resource(db, Media, tid, mid)
    if row.expense_id:
        check(
            not resource(db, Expense, tid, row.expense_id).deleted,
            "Receipt unavailable",
            404,
        )
    path = store.path(row.filename)
    mime = row.mime
    small = store.path(row.filename + ".thumb.jpg")
    if thumb and small.is_file():
        path, mime = small, "image/jpeg"
    check(path.is_file(), "File missing", 404)
    return FileResponse(
        path,
        media_type=mime,
        filename=path.name if download else None,
        headers={"Cache-Control": "private, no-store"},
    )


@router.delete("/{mid}")
def remove(tid: int, mid: int, db: DB, me: Me):
    t, m = access(db, tid, me.id, write=True)
    row = resource(db, Media, tid, mid)
    check(m.role != "member" or row.user_id == me.id)
    discard(db, row)
    changed(db, t, me, "deleted an upload", mid)
    return {"ok": True}
