"""Money never leaves integer minor units. Percentages are basis points."""

import hashlib
from collections import Counter, defaultdict
from datetime import date
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Query
from fastapi.encoders import jsonable_encoder
from pydantic import Field, StrictInt
from sqlalchemy import delete, func, select

from .activity import changed
from .auth import Me, Model
from .db import DB, access, check, resource
from .models import Audit, Expense, Media, Member, RequestKey, Settlement, Split, User
from .planning import MAX, MAX_AGGREGATE

router = APIRouter(prefix="/api/trips/{tid}", tags=["Ledger"])


class Entry(Model):
    key: UUID
    amount: int = Field(strict=True, gt=0, le=MAX)


class Bill(Entry):
    title: str = Field(min_length=1, max_length=120)
    date: date
    payer: StrictInt
    category: Literal[
        "Transportation",
        "Accommodation",
        "Food",
        "Activities",
        "Shopping",
        "Miscellaneous",
    ]
    description: str = Field(default="", max_length=2000)
    method: Literal["equal", "exact", "percentage"]
    participants: dict[int, StrictInt] = Field(min_length=1, max_length=500)
    version: int = Field(default=0, ge=0)


class Record(Entry):
    amount: int = Field(strict=True, gt=0, le=MAX_AGGREGATE)
    sender: StrictInt
    recipient: StrictInt


def allocate(total, method, shares):
    check(
        bool(shares) and all(0 <= w <= MAX for w in shares.values()),
        "Invalid participant shares",
        422,
    )
    if method == "exact":
        check(sum(shares.values()) == total, "Shares must equal the bill", 422)
        return shares.copy()
    if method == "percentage":
        check(sum(shares.values()) == 10000, "Percentages must total 100%", 422)
        weights = shares
    else:
        weights = dict.fromkeys(shares, 1)
    divisor = sum(weights.values())
    amounts = {}
    remainders = {}
    for uid, w in weights.items():
        amounts[uid], remainders[uid] = divmod(w * total, divisor)
    order = sorted(weights, key=lambda uid: (-remainders[uid], uid))
    for uid in order[: total - sum(amounts.values())]:
        amounts[uid] += 1
    check(sum(amounts.values()) == total, "Allocation mismatch", 500)
    return amounts


def match(nets):
    check(sum(nets.values()) == 0, "Unbalanced ledger", 500)
    debts = sorted([[-v, k] for k, v in nets.items() if v < 0], reverse=True)
    credits = sorted([[v, k] for k, v in nets.items() if v > 0], reverse=True)
    result = []
    i = j = 0
    while i < len(debts):
        amount = min(debts[i][0], credits[j][0])
        result.append(
            {"sender": debts[i][1], "recipient": credits[j][1], "amount": amount}
        )
        debts[i][0] -= amount
        credits[j][0] -= amount
        i += debts[i][0] == 0
        j += credits[j][0] == 0
    check(j == len(credits), "Settlement mismatch", 500)
    return result


def balances(db, tid):
    members = {
        u.id: {
            "id": u.id,
            "name": u.name,
            "role": m.role,
            "active": m.active,
            "paid": 0,
            "share": 0,
            "settled": 0,
        }
        for u, m in db.execute(
            select(User, Member)
            .join(Member)
            .filter(Member.trip_id == tid)
            .order_by(User.id)
        )
    }
    categories = Counter()
    dates = Counter()
    for payer, category, day, amount in db.execute(
        select(Expense.payer, Expense.category, Expense.date, Expense.amount).filter_by(
            trip_id=tid, deleted=False
        )
    ):
        members[payer]["paid"] += amount
        categories[category] += amount
        dates[str(day)] += amount
    for uid, amount in db.execute(
        select(Split.user_id, Split.amount)
        .join(Expense, Expense.id == Split.expense_id)
        .where(Expense.trip_id == tid, Expense.deleted.is_(False))
    ):
        members[uid]["share"] += amount
    for s, r, amount in db.execute(
        select(Settlement.sender, Settlement.recipient, Settlement.amount).filter_by(
            trip_id=tid
        )
    ):
        members[s]["settled"] += amount
        members[r]["settled"] -= amount
    for m in members.values():
        m["net"] = m["paid"] - m["share"] + m["settled"]
    return {
        "total": sum(categories.values()),
        "categories": dict(categories),
        "trend": dict(sorted(dates.items())),
        "members": list(members.values()),
        "suggestions": match({k: m["net"] for k, m in members.items()}),
    }


def replay(db, tid, uid, data, path):
    digest = hashlib.sha256((path + data.model_dump_json()).encode()).hexdigest()
    params = {"trip_id": tid, "user_id": uid, "key": str(data.key)}
    prev = db.scalar(select(RequestKey).filter_by(**params))
    check(
        not prev or prev.digest == digest,
        "Submission key already used for different data",
        409,
    )
    return prev or RequestKey(**params, digest=digest)


def snapshots(db, bills):
    """Fetch splits and receipt IDs once for the whole page."""
    ids = [bill.id for bill in bills]
    if not ids:
        return []
    groups = defaultdict(list)
    for split in db.scalars(select(Split).where(Split.expense_id.in_(ids))):
        groups[split.expense_id].append(split)
    receipts = dict(
        db.execute(
            select(Media.expense_id, Media.id).where(Media.expense_id.in_(ids))
        ).all()
    )
    return [
        {
            **jsonable_encoder(bill),
            "receipt": receipts.get(bill.id),
            "participants": {s.user_id: s.weight for s in groups[bill.id]},
            "shares": {s.user_id: s.amount for s in groups[bill.id]},
        }
        for bill in bills
    ]


def writable(bill, me, member, version):
    check(bill.creator == me.id or member.role != "member")
    check(
        not bill.deleted and version == bill.version,
        "This expense changed. Reload before editing.",
        409,
    )


@router.post("/expenses", status_code=201)
def create_bill(tid: int, data: Bill, db: DB, me: Me):
    return save(tid, data, db, me, None)


@router.put("/expenses/{eid}")
def edit_bill(tid: int, eid: int, data: Bill, db: DB, me: Me):
    return save(tid, data, db, me, eid)


def save(tid, data, db, me, eid):
    t, member = access(db, tid, me.id, write=True)
    key = replay(db, tid, me.id, data, f"expense/{eid}")
    if key.result:
        return key.result
    ids = set(db.scalars(select(Member.user_id).filter_by(trip_id=tid, active=True)))
    # Historical participants can stay on a corrected entry, but must never
    # be added to new charges after leaving.
    old_payer = None
    allowed = ids.copy()
    if eid is not None:
        bill = resource(db, Expense, tid, eid)
        writable(bill, me, member, data.version)
        old_payer = bill.payer
        allowed.update(db.scalars(select(Split.user_id).filter_by(expense_id=eid)))
    check(
        (data.payer in ids or data.payer == old_payer)
        and allowed.issuperset(data.participants),
        "Select trip members only",
        422,
    )
    amounts = allocate(data.amount, data.method, data.participants)
    if eid is not None:
        bill.version += 1
        db.execute(delete(Split).filter_by(expense_id=eid))
    else:
        bill = Expense(trip_id=tid, creator=me.id)
        db.add(bill)
    for name, value in data.model_dump(
        exclude={"participants", "key", "version"}
    ).items():
        setattr(bill, name, value)
    db.flush()
    spent = db.scalar(
        select(func.sum(Expense.amount)).filter_by(trip_id=tid, deleted=False)
    )
    check(spent <= MAX_AGGREGATE, "Trip expense limit reached", 422)
    for uid, amount in amounts.items():
        db.add(
            Split(
                trip_id=tid,
                expense_id=bill.id,
                user_id=uid,
                amount=amount,
                weight=data.participants[uid],
            )
        )
    result = snapshots(db, [bill])[0]
    key.result = jsonable_encoder(result)
    db.add(key)
    changed(
        db,
        t,
        me,
        "edited an expense" if eid else "added an expense",
        bill.id,
        key.result,
    )
    return result


@router.delete("/expenses/{eid}")
def void_bill(tid: int, eid: int, version: int, me: Me, db: DB):
    t, m = access(db, tid, me.id, write=True)
    bill = resource(db, Expense, tid, eid)
    writable(bill, me, m, version)
    bill.deleted = True
    bill.version += 1
    changed(db, t, me, "deleted an expense", eid, snapshots(db, [bill])[0])
    return {"ok": True}


@router.get("/expenses")
def expenses(tid: int, db: DB, me: Me, offset: int = Query(0, ge=0)):
    access(db, tid, me.id)
    bills = db.scalars(
        select(Expense)
        .filter_by(trip_id=tid, deleted=False)
        .order_by(Expense.id.desc())
        .limit(25)
        .offset(offset)
    ).all()
    return snapshots(db, bills)


@router.get("/expenses/{eid}/history")
def history(tid: int, eid: int, db: DB, me: Me, offset: int = Query(0, ge=0)):
    access(db, tid, me.id)
    resource(db, Expense, tid, eid)
    return db.scalars(
        select(Audit)
        .filter_by(trip_id=tid, target=eid)
        .where(Audit.action.like("%an expense"))
        .order_by(Audit.id.desc())
        .limit(25)
        .offset(offset)
    ).all()


@router.post("/settlements", status_code=201)
def record(tid: int, data: Record, db: DB, me: Me):
    t, m = access(db, tid, me.id, write=True)
    key = replay(db, tid, me.id, data, "settlement")
    if key.result:
        return key.result
    check(me.id in (data.sender, data.recipient) or m.role != "member")
    ledger = balances(db, tid)
    settled = db.scalar(select(func.sum(Settlement.amount)).filter_by(trip_id=tid))
    check(
        (settled or 0) + data.amount <= MAX_AGGREGATE,
        "Trip settlement limit reached",
        422,
    )
    net = {v["id"]: v["net"] for v in ledger["members"]}
    check(
        net.get(data.sender, 0) <= -data.amount
        and net.get(data.recipient, 0) >= data.amount,
        "Amount exceeds current outstanding balance",
        409,
    )
    row = Settlement(trip_id=tid, creator=me.id, **data.model_dump(exclude={"key"}))
    db.add(row)
    db.flush()
    key.result = jsonable_encoder(row)
    db.add(key)
    changed(db, t, me, "recorded a settlement", row.id)
    return key.result


@router.get("/settlements")
def records(tid: int, db: DB, me: Me, offset: int = Query(0, ge=0)):
    access(db, tid, me.id)
    return db.scalars(
        select(Settlement)
        .filter_by(trip_id=tid)
        .order_by(Settlement.id.desc())
        .offset(offset)
        .limit(25)
    ).all()
