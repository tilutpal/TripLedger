"""Revoking access must never erase another traveler's ledger history."""

from secrets import token_hex

from fastapi import APIRouter
from sqlalchemy import delete, select

from .activity import changed
from .auth import Me
from .db import DB, access, check
from .media import discard
from .models import Invite, Media, Member, Message, Notification, Trip

router = APIRouter(prefix="/api/trips/{tid}", tags=["Membership"])


def revoke_codes(db, tid):
    db.execute(delete(Invite).filter_by(trip_id=tid, used_by=None))


def find_member(db, tid, uid):
    target = db.scalar(select(Member).filter_by(trip_id=tid, user_id=uid, active=True))
    check(target, "Traveler not found", 404)
    return target


@router.delete("/members/{uid}")
def leave(tid: int, uid: int, db: DB, me: Me):
    trip, m = access(db, tid, me.id, write=True, archive=True)
    target = find_member(db, tid, uid)
    check(target.role != "owner", "Transfer ownership before leaving", 409)
    check(
        uid == me.id
        or m.role == "owner"
        or m.role == "admin"
        and target.role == "member"
    )
    target.active = False
    target.role = "member"
    revoke_codes(db, tid)
    changed(
        db, trip, me, "left the trip" if uid == me.id else "removed a traveler", uid
    )
    return {"ok": True}


@router.post("/owner/{uid}")
def transfer(tid: int, uid: int, db: DB, me: Me):
    trip, m = access(db, tid, me.id, write=True, archive=True)
    check(m.role == "owner" and uid != me.id)
    target = find_member(db, tid, uid)
    m.role = "admin"
    target.role = "owner"
    revoke_codes(db, tid)
    changed(db, trip, me, "transferred ownership", uid)
    return {"ok": True}


def close_account(db, me):
    pairs = db.execute(
        select(Trip, Member)
        .join(Member)
        .where(Member.user_id == me.id)
        .order_by(Trip.id)
        .with_for_update()
    ).all()
    for t, m in pairs:
        if m.role == "owner":
            other = db.scalar(
                select(Member.id)
                .filter_by(trip_id=t.id, active=True)
                .where(Member.user_id != me.id)
            )
            check(
                not other,
                "Transfer ownership of your shared trips before closing your account",
                409,
            )
    me.closed = True
    me.name = f"Former traveler {me.id}"
    me.email = token_hex(20) + "@closed.invalid"
    me.password_hash = "disabled"
    db.execute(delete(Notification).filter_by(user_id=me.id))
    db.execute(delete(Message).filter_by(user_id=me.id))
    for media in db.scalars(
        select(Media).filter_by(user_id=me.id).where(Media.purpose != "receipt")
    ).all():
        discard(db, media)
    for trip, m in pairs:
        if m.active:
            revoke_codes(db, trip.id)
        m.active = False
        if m.role == "owner":
            trip.completed = True
            trip.archived = True
        changed(db, trip, me, "closed their account")
