"""Rehearse a SQLite copy into the currently selected database inside a rollback."""

from datetime import date
from uuid import uuid4

from app.db import engine
from app.ledger import balances
from app.models import Base, Expense, Login, Member, Split, Trip, User
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import Session
from transfer import copy_records


def exercise_restore():
    # Fixture calls this once before tests create any application data.
    source = create_engine("sqlite://")
    Base.metadata.create_all(source)
    with engine.connect() as dest, source.begin() as src:
        revision = dest.scalar(text("SELECT version_num FROM alembic_version"))
        src.exec_driver_sql("CREATE TABLE alembic_version (version_num VARCHAR(32))")
        src.execute(
            text("INSERT INTO alembic_version VALUES(:revision)"),
            {"revision": revision},
        )
        for uid in [41, 42]:
            src.execute(
                User.__table__.insert().values(
                    id=uid,
                    email=f"copy{uid}@example.com",
                    password_hash=uuid4().hex,
                    name="Traveler",
                )
            )
        src.execute(
            Trip.__table__.insert().values(
                id=5,
                name="Copy test",
                destinations="Hill",
                start=date.today(),
                end=date.today(),
                description="",
                currency="INR",
                budget=10000,
            )
        )
        for uid, role in [(41, "owner"), (42, "member")]:
            src.execute(
                Member.__table__.insert().values(trip_id=5, user_id=uid, role=role)
            )
        src.execute(
            Expense.__table__.insert().values(
                id=7,
                trip_id=5,
                payer=41,
                creator=41,
                description="",
                method="equal",
                title="Lunch",
                amount=301,
                date=date.today(),
                category="Food",
            )
        )
        for uid, n in [(41, 151), (42, 150)]:
            src.execute(
                Split.__table__.insert().values(
                    trip_id=5, user_id=uid, expense_id=7, weight=1, amount=n
                )
            )
        copy_records(src, dest)
        with Session(bind=dest) as db:
            assert balances(db, 5)["suggestions"] == [
                {"sender": 42, "recipient": 41, "amount": 150}
            ]
            assert not db.scalar(select(Login.id))
            new = User(
                email="newcopy@example.com", name="Next", password_hash=uuid4().hex
            )
            db.add(new)
            db.flush()
            assert new.id > 42
        dest.rollback()
    source.dispose()
