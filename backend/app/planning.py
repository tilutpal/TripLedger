import hashlib
import secrets
from datetime import date, timedelta
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Query, Request
from fastapi.encoders import jsonable_encoder
from pydantic import Field, HttpUrl, TypeAdapter, model_validator
from sqlalchemy import delete, func, select, update

from . import mail
from .activity import changed
from .auth import Address, Me, Model
from .db import DB, access, check, resource
from .models import (
    Audit,
    Day,
    Invite,
    Item,
    Media,
    Member,
    Message,
    Notification,
    Trip,
    User,
    now,
)
from .runtime import limit

router = APIRouter(prefix="/api", tags=["Planning"])
MAX = 10**12
# Leave headroom for signed balance differences in JSON clients.
MAX_AGGREGATE = 10**15
CURRENCIES = [
    "INR",
    "USD",
    "EUR",
    "GBP",
    "AUD",
    "CAD",
    "JPY",
    "KWD",
    "CHF",
    "NZD",
    "SGD",
    "AED",
    "THB",
]


class Plan(Model):
    name: str = Field(min_length=1, max_length=100)
    description: str = Field(default="", max_length=2000)
    destinations: str = Field(min_length=1, max_length=500)
    start: date
    end: date
    currency: str
    budget: int = Field(ge=0, le=MAX, strict=True)

    @model_validator(mode="after")
    def valid(self):
        if (
            not 0 <= (self.end - self.start).days < 366
            or self.currency not in CURRENCIES
        ):
            raise ValueError("Check currency and enter a date range of 1–366 days")
        return self


class Join(Model):
    token: str = Field(min_length=20, max_length=100)


class Activity(Model):
    day_id: int
    title: str = Field(min_length=1, max_length=120)
    kind: Literal["Activity", "Destination", "Transportation", "Accommodation"]
    location: str = Field(default="", max_length=160)
    start: str = Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    end: str = Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    estimate: int = Field(ge=0, le=MAX, strict=True)
    notes: str = Field(default="", max_length=2000)
    link: str = Field(default="", max_length=1000)
    status: Literal["Planned", "Completed", "Cancelled"] = "Planned"

    @model_validator(mode="after")
    def valid(self):
        if self.start >= self.end:
            raise ValueError("End must follow start on the same day")
        if self.link:
            self.link = str(TypeAdapter(HttpUrl).validate_python(self.link))
        return self


def dates(db, t):
    for offset in range((t.end - t.start).days + 1):
        db.add(Day(trip_id=t.id, date=t.start + timedelta(days=offset)))


@router.post("/trips", status_code=201)
def create(data: Plan, me: Me, db: DB):
    t = Trip(**data.model_dump())
    db.add(t)
    db.flush()
    db.add(Member(trip_id=t.id, user_id=me.id, role="owner"))
    dates(db, t)
    db.flush()
    changed(db, t, me, "created the trip")
    return t


@router.put("/trips/{tid}")
def update_trip(tid: int, data: Plan, me: Me, db: DB):
    t, _ = access(db, tid, me.id, True, True)
    check(t.currency == data.currency, "Currency is fixed for this trip", 409)
    if (t.start, t.end) != (data.start, data.end):
        check(
            not db.scalar(select(Item.id).filter_by(trip_id=tid)) and not t.completed,
            "Dates are locked once activities exist or a trip is complete",
            409,
        )
        db.execute(delete(Day).filter_by(trip_id=tid))
        t.start, t.end = data.start, data.end
        dates(db, t)
    for k, v in data.model_dump().items():
        setattr(t, k, v)
    changed(db, t, me, "edited trip details")
    return t


@router.post("/trips/{tid}/state/{state}")
def transition(
    tid: int, state: Literal["complete", "archive", "restore"], me: Me, db: DB
):
    t, _ = access(db, tid, me.id, True, True, archive=True)
    if state == "complete":
        check(not t.completed, "Already completed", 409)
        t.completed = True
    else:
        check(
            t.completed and (state == "restore") == t.archived,
            "Invalid trip transition",
            409,
        )
        t.archived = state == "archive"
    changed(
        db,
        t,
        me,
        {"complete": "completed", "archive": "archived", "restore": "restored"}[state]
        + " the trip",
    )
    return t


@router.post("/trips/{tid}/invites", status_code=201)
def invite(
    tid: int,
    me: Me,
    db: DB,
    req: Request,
    tasks: BackgroundTasks,
    data: Address | None = None,
):
    limit(req, "invites", 30)
    t, _ = access(db, tid, me.id, True, True)
    token = secrets.token_urlsafe(32)
    db.add(
        Invite(
            trip_id=tid,
            digest=hashlib.sha256(token.encode()).hexdigest(),
            recipient=mail.digest(data.email.lower()) if data else None,
            expires=now() + timedelta(days=3),
        )
    )
    changed(db, t, me, "issued an invitation", report=False)
    if data:
        tasks.add_task(mail.deliver, data.email.lower(), "invite", token)
        return {"queued": True}
    return {"token": token}


@router.post("/join")
def join(data: Join, me: Me, db: DB, req: Request):
    limit(req, "join")
    digest = mail.digest(data.token)
    tid = db.scalar(select(Invite.trip_id).filter_by(digest=digest))
    check(tid, "Invitation expired or invalid", 404)
    t = db.scalar(select(Trip).filter_by(id=tid).with_for_update())
    inv = db.scalar(select(Invite).filter_by(digest=digest).with_for_update())
    check(
        inv and inv.expires > now() and not inv.used_by,
        "Invitation expired or invalid",
        404,
    )
    check(
        not inv.recipient or (me.verified and inv.recipient == mail.digest(me.email)),
        "Sign in with the verified email that received this invitation",
    )
    check(not t.archived, "Trip archived", 409)
    existing = db.scalar(select(Member).filter_by(trip_id=t.id, user_id=me.id))
    check(not existing or not existing.active, "Already a member", 409)
    inv.used_by = me.id
    if existing:
        existing.active = True
        existing.role = "member"
    else:
        db.add(Member(trip_id=t.id, user_id=me.id, role="member"))
    db.flush()
    changed(db, t, me, "joined the trip")
    return t


@router.put("/trips/{tid}/members/{uid}/{role}")
def change_role(tid: int, uid: int, role: Literal["member", "admin"], me: Me, db: DB):
    t, m = access(db, tid, me.id, True, True)
    check(m.role == "owner" and uid != me.id)
    target = db.scalar(select(Member).filter_by(user_id=uid, trip_id=tid, active=True))
    check(target, "No such member", 404)
    target.role = role
    changed(db, t, me, "changed a member role", uid)
    return target


def card(db, t, m):
    from .ledger import balances

    ledger = balances(db, t.id)
    unread = db.scalar(
        select(func.count(Message.id))
        .filter_by(trip_id=t.id)
        .where(Message.id > m.read_to, Message.user_id != m.user_id)
    )
    cover = db.scalar(select(Media.id).filter_by(trip_id=t.id, purpose="cover"))
    status = (
        "Archived"
        if t.archived
        else "Completed"
        if t.completed
        else "Upcoming"
        if date.today() < t.start
        else "Ongoing"
        if date.today() <= t.end
        else "Past"
    )
    return {
        **jsonable_encoder(t),
        "role": m.role,
        "status": status,
        "cover": cover,
        "unread": unread,
        **ledger,
    }


@router.get("/trips")
def dashboard(me: Me, db: DB, offset: int = Query(0, ge=0)):
    pairs = db.execute(
        select(Trip, Member)
        .join(Member)
        .where(Member.user_id == me.id, Member.active.is_(True))
        .order_by(Trip.id.desc())
        .offset(offset)
        .limit(20)
    )
    return [card(db, t, m) for t, m in pairs]


@router.get("/notifications")
def alerts(me: Me, db: DB):
    return [
        {
            "id": n.id,
            "seen": n.seen,
            "action": a.action,
            "name": u.name,
            "trip": t.name,
            "tid": t.id,
            "created": a.created,
        }
        for n, a, u, t in db.execute(
            select(Notification, Audit, User, Trip)
            .join_from(Notification, Audit)
            .join_from(Audit, User, Audit.user_id == User.id)
            .join_from(Audit, Trip)
            .join(Member, (Member.trip_id == Trip.id) & (Member.user_id == me.id))
            .where(Notification.user_id == me.id, Member.active.is_(True))
            .order_by(Notification.id.desc())
            .limit(20)
        )
    ]


@router.post("/notifications/read")
def mark_read(me: Me, db: DB):
    db.execute(update(Notification).filter_by(user_id=me.id).values(seen=True))
    return {"ok": True}


@router.get("/trips/{tid}")
def overview(tid: int, me: Me, db: DB):
    t, m = access(db, tid, me.id)
    days = db.scalars(select(Day).filter_by(trip_id=tid).order_by(Day.date)).all()
    recent = db.scalars(
        select(Audit).filter_by(trip_id=tid).order_by(Audit.id.desc()).limit(12)
    ).all()
    estimate = db.scalar(
        select(func.sum(Item.estimate))
        .filter_by(trip_id=tid)
        .where(Item.status != "Cancelled")
    )
    return {
        **card(db, t, m),
        "days": days,
        "estimate": int(estimate or 0),
        "recent": [
            {"user_id": a.user_id, "action": a.action, "created": a.created}
            for a in recent
        ],
    }


@router.get("/trips/{tid}/items")
def itinerary(tid: int, me: Me, db: DB, day_id: int):
    access(db, tid, me.id)
    return db.scalars(
        select(Item)
        .filter_by(trip_id=tid, day_id=day_id)
        .order_by(Item.position, Item.id)
    ).all()


@router.post("/trips/{tid}/items", status_code=201)
def create_item(tid: int, data: Activity, me: Me, db: DB):
    return save_item(tid, data, me, db)


@router.put("/trips/{tid}/items/{iid}")
def save_item(tid: int, data: Activity, me: Me, db: DB, iid: int | None = None):
    t, _ = access(db, tid, me.id, write=True)
    resource(db, Day, tid, data.day_id)
    item = resource(db, Item, tid, iid) if iid else Item(trip_id=tid, creator=me.id)
    if item.day_id != data.day_id:
        stmt = select(Item.position).filter_by(trip_id=tid, day_id=data.day_id)
        positions = db.scalars(stmt).all()
        check(len(positions) < 100, "Limit of 100 activities per day", 409)
        item.position = max(positions, default=0) + 1
    for k, v in data.model_dump().items():
        setattr(item, k, v)
    item.editor = me.id
    db.add(item)
    db.flush()
    estimate = db.scalar(
        select(func.sum(Item.estimate))
        .filter_by(trip_id=tid)
        .where(Item.status != "Cancelled")
    )
    check((estimate or 0) <= MAX_AGGREGATE, "Trip estimate limit reached", 422)
    changed(db, t, me, "updated an activity" if iid else "planned an activity", item.id)
    return item


@router.post("/trips/{tid}/items/{iid}/move/{direction}")
def move(tid: int, iid: int, direction: Literal["up", "down"], me: Me, db: DB):
    t, _ = access(db, tid, me.id, write=True)
    item = resource(db, Item, tid, iid)
    items = db.scalars(
        select(Item).filter_by(trip_id=tid, day_id=item.day_id).order_by(Item.position)
    ).all()
    index = items.index(item) + (1 if direction == "down" else -1)
    check(0 <= index < len(items), "Cannot move further", 409)
    other = items[index]
    item.position, other.position = other.position, item.position
    item.editor = other.editor = me.id
    changed(db, t, me, "reordered the itinerary")
    return item


@router.delete("/trips/{tid}/items/{iid}")
def remove_item(tid: int, iid: int, db: DB, me: Me):
    t, _ = access(db, tid, me.id, write=True)
    db.delete(resource(db, Item, tid, iid))
    changed(db, t, me, "removed an activity", iid)
    return {"ok": True}
