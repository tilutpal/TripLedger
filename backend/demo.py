"""Local-only sample accounts. Passwords are shown only on a terminal."""

import argparse
import hmac
import secrets
import sys
from datetime import date, timedelta
from uuid import uuid4

from app.auth import hasher
from app.config import DATA, ROOT, URL
from app.db import Sessions
from app.ledger import Bill, create_bill
from app.models import Day, Member, User
from app.planning import Activity, Plan, create, save_item
from sqlalchemy import select


def prepare():
    if (
        DATA != ROOT / ".local"
        or URL != f"sqlite:///{(DATA / 'ledger.sqlite').as_posix()}"
    ):
        raise SystemExit(
            "Sample accounts are restricted to the default local SQLite database"
        )
    path = DATA / "demo.key"
    if not path.exists():
        path.write_bytes(secrets.token_bytes(32))
        path.chmod(0o600)
    credentials = {}
    people = []
    with Sessions.begin() as db:
        for name in ("Mira", "Arun"):
            email = name.lower() + ".demo@example.com"
            password = hmac.digest(path.read_bytes(), email.encode(), "sha256").hex()[
                :24
            ]
            credentials[email] = password
            user = db.scalar(select(User).filter_by(email=email))
            if user:
                if not hasher.verify(user.password_hash, password):
                    raise SystemExit("Sample email already in use")
            else:
                user = User(name=name, email=email, password_hash=hasher.hash(password))
                db.add(user)
                db.flush()
            people.append(user)
        owner, guest = people
        if not db.scalar(select(Member).filter_by(user_id=owner.id)):
            start = date.today() + timedelta(days=7)
            trip = create(
                Plan(
                    name="Coastal weekend · Demo",
                    description="Fictional sample trip for exploring the planner. Prices and activities are examples.",
                    destinations="Amalfi Coast",
                    start=start,
                    end=start + timedelta(days=2),
                    currency="EUR",
                    budget=60000,
                ),
                owner,
                db,
            )
            db.add(Member(trip_id=trip.id, user_id=guest.id, role="member"))
            db.flush()
            day = db.scalar(select(Day).filter_by(trip_id=trip.id, date=start))
            save_item(
                trip.id,
                Activity(
                    day_id=day.id,
                    title="Sketch the coastline",
                    kind="Activity",
                    start="10:00",
                    end="11:00",
                    estimate=0,
                ),
                guest,
                db,
            )
            create_bill(
                trip.id,
                Bill(
                    key=uuid4(),
                    title="Sample room reservation",
                    amount=15501,
                    date=date.today(),
                    payer=owner.id,
                    category="Accommodation",
                    method="equal",
                    participants={owner.id: 1, guest.id: 1},
                ),
                db,
                owner,
            )
    return credentials


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--prepare",
        action="store_true",
        help="Create sample records without displaying credentials",
    )
    opts = parser.parse_args()
    accounts = prepare()
    if not opts.prepare:
        if not sys.stdout.isatty():
            raise SystemExit(
                "Use an interactive terminal to view local sample credentials"
            )
        for email, password in accounts.items():
            print(email, password)
