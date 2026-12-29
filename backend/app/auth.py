import secrets
from datetime import timedelta, timezone
from typing import Annotated

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, ConfigDict, EmailStr, Field
from sqlalchemy import delete, select

from .config import KEY, SECURE
from .db import DB, check
from .models import Login, Member, User, now
from .runtime import limit

router = APIRouter(prefix="/api/auth", tags=["Account"])
hasher = PasswordHasher()
dummy = hasher.hash(secrets.token_hex(24))


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Credentials(BaseModel):
    email: EmailStr
    password: str = Field(min_length=10, max_length=128)


class Register(Credentials):
    name: str = Field(min_length=1, max_length=60)


class Profile(Model):
    name: str = Field(min_length=1, max_length=60)


class Account(BaseModel):
    id: int
    name: str
    email: str


def issue(res, session):
    for kind, expiry, path in [
        ("access", now() + timedelta(minutes=15), "/"),
        ("refresh", session.expires, "/api/auth"),
    ]:
        stamp = expiry.replace(tzinfo=timezone.utc)
        token = jwt.encode(
            {
                "sub": str(session.user_id),
                "sid": session.id,
                "kind": kind,
                "nonce": session.nonce,
                "exp": stamp,
            },
            KEY,
            algorithm="HS256",
        )
        res.set_cookie(
            kind,
            token,
            expires=stamp,
            path=path,
            httponly=True,
            samesite="strict",
            secure=SECURE,
        )


def authenticate(db, token, kind="access"):
    try:
        data = jwt.decode(
            token or "",
            KEY,
            algorithms=["HS256"],
            options={"require": ["sub", "kind", "sid", "exp", "nonce"]},
        )
    except jwt.InvalidTokenError:
        check(False, "Sign in to continue", 401)
    stmt = select(Login).filter_by(id=data["sid"])
    if kind == "refresh":
        stmt = stmt.with_for_update()
    session = db.scalar(stmt)
    check(
        session
        and data["kind"] == kind
        and data["sub"] == str(session.user_id)
        and session.expires > now()
        and session.nonce == data["nonce"],
        "Session expired",
        401,
    )
    return session


def current(req: Request, db: DB):
    session = authenticate(db, req.cookies.get("access"))
    return db.get(User, session.user_id)


Me = Annotated[User, Depends(current, scope="function")]


def login_session(db, res, user):
    db.execute(delete(Login).where(Login.expires <= now()))
    session = Login(user_id=user.id, expires=now() + timedelta(days=14))
    db.add(session)
    db.flush()
    issue(res, session)
    return user


@router.post("/register", response_model=Account, status_code=201)
def register(data: Register, req: Request, res: Response, db: DB):
    limit(req, "register", 8)
    check(data.name.strip(), "Enter a name", 422)
    check(
        not db.scalar(select(User).filter_by(email=data.email.lower())),
        "Email already registered",
        409,
    )
    user = User(
        name=data.name.strip(),
        email=data.email.lower(),
        password_hash=hasher.hash(data.password),
    )
    db.add(user)
    db.flush()
    return login_session(db, res, user)


@router.post("/login", response_model=Account)
def login(data: Credentials, req: Request, res: Response, db: DB):
    limit(req, "login")
    user = db.scalar(select(User).filter_by(email=data.email.lower()))
    try:
        hasher.verify(user.password_hash if user else dummy, data.password)
    except VerifyMismatchError:
        check(False, "Incorrect email or password", 401)
    check(user, "Incorrect email or password", 401)
    return login_session(db, res, user)


@router.post("/refresh", response_model=Account)
def refresh(req: Request, res: Response, db: DB):
    limit(req, "refresh", 60)
    session = authenticate(db, req.cookies.get("refresh"), "refresh")
    session.nonce = secrets.token_hex(24)
    issue(res, session)
    return db.get(User, session.user_id)


@router.post("/logout")
def logout(req: Request, res: Response, db: DB):
    from fastapi import HTTPException

    try:
        db.delete(authenticate(db, req.cookies.get("refresh"), "refresh"))
    except HTTPException:
        pass
    res.delete_cookie("access", path="/")
    res.delete_cookie("refresh", path="/api/auth")
    return {"ok": True}


@router.get("/me", response_model=Account)
def profile(me: Me):
    return me


@router.put("/me", response_model=Account)
def rename(data: Profile, db: DB, me: Me):
    from .activity import changed
    from .db import access

    me.name = data.name
    for tid in db.scalars(
        select(Member.trip_id).filter_by(user_id=me.id).order_by(Member.trip_id)
    ).all():
        trip, _ = access(db, tid, me.id, write=True, archive=True)
        changed(db, trip, me, "updated their name")
    return me
