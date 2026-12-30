from typing import Annotated

from fastapi import Depends, HTTPException, Request
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session, sessionmaker

from .config import URL
from .models import Member, Trip

sqlite = URL.startswith("sqlite")
engine = create_engine(
    URL,
    connect_args={"check_same_thread": False, "timeout": 20} if sqlite else {},
    pool_pre_ping=True,
)
if sqlite:

    @event.listens_for(engine, "connect")
    def setup(conn, _):
        conn.execute("PRAGMA foreign_keys=ON")


Sessions = sessionmaker(engine, expire_on_commit=False)


def check(ok, detail="Access denied", code=403):
    if not ok:
        raise HTTPException(code, detail)


def transaction(request: Request):
    with Sessions() as db:
        read_only = request.method in ("GET", "HEAD")
        # Each dashboard reads multiple tables. Use a single snapshot even
        # when another client is concurrently replacing an expense's splits.
        if sqlite:
            db.connection().exec_driver_sql("BEGIN" if read_only else "BEGIN IMMEDIATE")
        elif read_only and engine.dialect.name == "postgresql":
            db.connection().exec_driver_sql(
                "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"
            )
        with_cleanup = db.info.setdefault("rollback", [])
        try:
            yield db
            db.commit()
        except Exception:
            db.rollback()
            for fn in with_cleanup:
                fn()
            raise
        for fn in db.info.get("committed", []):
            fn()


DB = Annotated[Session, Depends(transaction, scope="function")]


def access(db, tid, uid, admin=False, write=False, archive=False):
    stmt = select(Trip).where(Trip.id == tid)
    if write:
        stmt = stmt.with_for_update()
    trip = db.scalar(stmt)
    member = db.scalar(select(Member).filter_by(trip_id=tid, user_id=uid, active=True))
    check(trip and member, "Trip not found", 404)
    check(not admin or member.role in ("owner", "admin"))
    check(
        not write or archive or not trip.archived, "Archived trips are read-only", 409
    )
    return trip, member


def resource(db, model, tid, rid):
    row = db.scalar(select(model).filter_by(id=rid, trip_id=tid))
    check(row, "Record not found", 404)
    return row
