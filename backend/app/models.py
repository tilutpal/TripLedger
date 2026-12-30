from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase


def now():
    return datetime.now(UTC).replace(tzinfo=None)


class Base(DeclarativeBase):
    pass


class Row:
    id = Column(Integer, primary_key=True)
    created = Column(DateTime, nullable=False, default=now)


def fk(name, **kwargs):
    return Column(
        Integer, ForeignKey(name + ".id", ondelete="CASCADE"), nullable=False, **kwargs
    )


class User(Row, Base):
    __tablename__ = "users"
    name = Column(String(60), nullable=False)
    email = Column(String(254), unique=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    verified = Column(Boolean, nullable=False, default=False, server_default="0")
    closed = Column(Boolean, nullable=False, default=False, server_default="0")


class AccountToken(Row, Base):
    __tablename__ = "account_tokens"
    user_id = fk("users")
    kind = Column(String(10), nullable=False)
    digest = Column(String(64), nullable=False, unique=True)
    expires = Column(DateTime, nullable=False)
    __table_args__ = (UniqueConstraint("user_id", "kind"),)


class Login(Row, Base):
    __tablename__ = "sessions"
    user_id = fk("users", index=True)
    nonce = Column(String(64), nullable=False, default=lambda: uuid4().hex)
    expires = Column(DateTime, nullable=False, index=True)


class Trip(Row, Base):
    __tablename__ = "trips"
    name = Column(String(100), nullable=False)
    description = Column(Text, nullable=False)
    destinations = Column(String(500), nullable=False)
    start = Column(Date, nullable=False)
    end = Column(Date, nullable=False)
    currency = Column(String(3), nullable=False)
    budget = Column(BigInteger, nullable=False)
    completed = Column(Boolean, default=False, nullable=False)
    archived = Column(Boolean, default=False, nullable=False)
    __table_args__ = (
        CheckConstraint('"end" >= start AND budget >= 0'),
        CheckConstraint("NOT archived OR completed"),
    )


class Member(Row, Base):
    __tablename__ = "members"
    trip_id = fk("trips")
    user_id = fk("users", index=True)
    role = Column(String(10), nullable=False)
    read_to = Column(Integer, nullable=False, default=0)
    active = Column(Boolean, nullable=False, default=True, server_default="1")
    __table_args__ = (
        UniqueConstraint("trip_id", "user_id"),
        CheckConstraint("role IN ('owner','admin','member')"),
    )


class Invite(Row, Base):
    __tablename__ = "invitations"
    trip_id = fk("trips", index=True)
    digest = Column(String(64), unique=True, nullable=False)
    expires = Column(DateTime, nullable=False)
    used_by = Column(Integer, ForeignKey("users.id"))
    recipient = Column(String(64))


class Day(Row, Base):
    __tablename__ = "days"
    trip_id = fk("trips")
    date = Column(Date, nullable=False)
    __table_args__ = (
        UniqueConstraint("trip_id", "date"),
        UniqueConstraint("trip_id", "id"),
    )


def member_ref(key):
    return ForeignKeyConstraint(
        ["trip_id", key], ["members.trip_id", "members.user_id"]
    )


class Item(Row, Base):
    __tablename__ = "items"
    trip_id = fk("trips")
    day_id = Column(Integer, nullable=False)
    title = Column(String(120), nullable=False)
    kind = Column(String(30), nullable=False)
    location = Column(String(160), nullable=False)
    start = Column(String(5), nullable=False)
    end = Column(String(5), nullable=False)
    estimate = Column(BigInteger, nullable=False)
    notes = Column(Text, nullable=False)
    link = Column(String(1000), nullable=False)
    status = Column(String(15), nullable=False)
    position = Column(Integer, nullable=False)
    creator = Column(Integer, nullable=False)
    editor = Column(Integer, nullable=False)
    modified = Column(DateTime, default=now, onupdate=now, nullable=False)
    __table_args__ = (
        ForeignKeyConstraint(
            ["trip_id", "day_id"], ["days.trip_id", "days.id"], ondelete="CASCADE"
        ),
        member_ref("creator"),
        member_ref("editor"),
        Index("item_order", "trip_id", "day_id", "position"),
        CheckConstraint("estimate >= 0"),
    )


class Expense(Row, Base):
    __tablename__ = "expenses"
    trip_id = fk("trips")
    title = Column(String(120), nullable=False)
    amount = Column(BigInteger, nullable=False)
    date = Column(Date, nullable=False)
    payer = Column(Integer, nullable=False)
    category = Column(String(30), nullable=False)
    description = Column(Text, nullable=False)
    method = Column(String(12), nullable=False)
    creator = Column(Integer, nullable=False)
    version = Column(Integer, nullable=False, default=1)
    deleted = Column(Boolean, nullable=False, default=False)
    __table_args__ = (
        UniqueConstraint("trip_id", "id"),
        member_ref("payer"),
        member_ref("creator"),
        CheckConstraint("amount>0"),
        Index("expense_date", "trip_id", "date"),
    )


class Split(Row, Base):
    __tablename__ = "splits"
    trip_id = Column(Integer, nullable=False)
    expense_id = Column(Integer, nullable=False)
    user_id = Column(Integer, nullable=False)
    amount = Column(BigInteger, nullable=False)
    weight = Column(BigInteger, nullable=False)
    __table_args__ = (
        ForeignKeyConstraint(
            ["trip_id", "expense_id"],
            ["expenses.trip_id", "expenses.id"],
            ondelete="CASCADE",
        ),
        member_ref("user_id"),
        UniqueConstraint("expense_id", "user_id"),
        CheckConstraint("amount>=0 AND weight>=0"),
    )


class Settlement(Row, Base):
    __tablename__ = "settlements"
    trip_id = fk("trips", index=True)
    sender = Column(Integer, nullable=False)
    recipient = Column(Integer, nullable=False)
    amount = Column(BigInteger, nullable=False)
    creator = Column(Integer, nullable=False)
    __table_args__ = (
        member_ref("sender"),
        member_ref("recipient"),
        member_ref("creator"),
        CheckConstraint("amount>0 AND sender <> recipient"),
    )


class RequestKey(Row, Base):
    __tablename__ = "request_keys"
    trip_id = fk("trips")
    user_id = Column(Integer, nullable=False)
    key = Column(String(36), nullable=False)
    digest = Column(String(64), nullable=False)
    result = Column(JSON, nullable=False)
    __table_args__ = (
        member_ref("user_id"),
        UniqueConstraint("trip_id", "user_id", "key"),
    )


class Message(Row, Base):
    __tablename__ = "messages"
    trip_id = fk("trips")
    user_id = Column(Integer, nullable=False)
    body = Column(String(2000), nullable=False)
    __table_args__ = (
        member_ref("user_id"),
        Index("chat_page", "trip_id", "id"),
        {"sqlite_autoincrement": True},
    )


class Media(Row, Base):
    __tablename__ = "media"
    trip_id = fk("trips", index=True)
    user_id = Column(Integer, nullable=False)
    purpose = Column(String(12), nullable=False)
    expense_id = Column(Integer, nullable=True)
    filename = Column(String(64), nullable=False, unique=True)
    caption = Column(String(240), nullable=False)
    mime = Column(String(32), nullable=False)
    __table_args__ = (
        member_ref("user_id"),
        ForeignKeyConstraint(
            ["trip_id", "expense_id"],
            ["expenses.trip_id", "expenses.id"],
            ondelete="CASCADE",
        ),
        UniqueConstraint("expense_id"),
    )


class Summary(Row, Base):
    __tablename__ = "summaries"
    trip_id = fk("trips", unique=True)
    data = Column(JSON, nullable=False)
    generated = Column(DateTime, nullable=False, default=now, onupdate=now)


class Audit(Row, Base):
    __tablename__ = "audit_logs"
    trip_id = fk("trips")
    user_id = Column(Integer, nullable=False)
    action = Column(String(80), nullable=False)
    target = Column(Integer)
    details = Column(JSON)
    __table_args__ = (
        member_ref("user_id"),
        Index("audit_lookup", "trip_id", "action", "target"),
    )


class Notification(Row, Base):
    __tablename__ = "notifications"
    user_id = fk("users", index=True)
    audit_id = fk("audit_logs")
    seen = Column(Boolean, nullable=False, default=False)
