import secrets
from datetime import UTC, timedelta
from typing import Annotated

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import APIRouter, BackgroundTasks, Depends, Request, Response
from pydantic import BaseModel, ConfigDict, EmailStr, Field
from sqlalchemy import delete, select

from . import config, mail
from .config import KEY, SECURE
from .db import DB, check
from .models import AccountToken, Login, Member, User, now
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
    verified: bool
    verification_required: bool = config.PUBLIC
    local_mail: bool = config.MAIL_MODE == "local"


class CurrentPassword(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)


class ChangePassword(CurrentPassword):
    new_password: str = Field(min_length=10, max_length=128)


class Address(Model):
    email: EmailStr


class Confirmation(BaseModel):
    code: str = Field(min_length=20, max_length=100)


class Reset(Confirmation):
    new_password: str = Field(min_length=10, max_length=128)


def issue(res, session):
    for kind, expiry, path in [
        ("access", now() + timedelta(minutes=15), "/"),
        ("refresh", session.expires, "/api/auth"),
    ]:
        stamp = expiry.replace(tzinfo=UTC)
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
    stmt = select(User).filter_by(id=session.user_id, closed=False)
    if req.method not in ("GET", "HEAD"):
        stmt = stmt.with_for_update()
    user = db.scalar(stmt)
    check(user, "Session expired", 401)
    if req.method not in ("GET", "HEAD"):
        check(
            db.scalar(
                select(Login.id).filter_by(
                    id=session.id, user_id=user.id, nonce=session.nonce
                )
            ),
            "Session expired",
            401,
        )
    return user


SignedIn = Annotated[User, Depends(current, scope="function")]


def enabled(me: SignedIn):
    check(
        not config.PUBLIC or me.verified,
        "Verify your email in Profile before using trips",
    )
    return me


Me = Annotated[User, Depends(enabled, scope="function")]


def login_session(db, res, user):
    db.execute(delete(Login).where(Login.expires <= now()))
    session = Login(user_id=user.id, expires=now() + timedelta(days=14))
    db.add(session)
    db.flush()
    issue(res, session)
    return user


@router.post("/register", response_model=Account, status_code=201)
def register(
    data: Register, req: Request, res: Response, db: DB, tasks: BackgroundTasks
):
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
    if config.PUBLIC:
        tasks.add_task(mail.send_code, user.email, "verify")
    return login_session(db, res, user)


@router.post("/login", response_model=Account)
def login(data: Credentials, req: Request, res: Response, db: DB):
    limit(req, "login")
    user = db.scalar(
        select(User).filter_by(email=data.email.lower(), closed=False).with_for_update()
    )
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
    clear_cookies(res)
    return {"ok": True}


@router.get("/me", response_model=Account)
def profile(me: SignedIn):
    return me


@router.put("/me", response_model=Account)
def rename(data: Profile, db: DB, me: SignedIn):
    from .activity import changed

    me.name = data.name
    from .models import Trip

    for trip, active in db.execute(
        select(Trip, Member.active)
        .join(Member)
        .where(Member.user_id == me.id)
        .order_by(Trip.id)
        .with_for_update()
    ).all():
        if active:
            changed(db, trip, me, "updated their name")
        elif trip.completed:
            from .reports import regenerate

            regenerate(db, trip)
    return me


def confirm_password(req, user, password):
    limit(req, "confirm", 10)
    try:
        hasher.verify(user.password_hash, password)
    except VerifyMismatchError:
        check(False, "Current password is incorrect", 403)


def revoke(db, user):
    db.execute(delete(Login).filter_by(user_id=user.id))
    db.execute(delete(AccountToken).filter_by(user_id=user.id))


def clear_cookies(res):
    res.delete_cookie("access", path="/")
    res.delete_cookie("refresh", path="/api/auth")


@router.post("/password")
def change_password(
    data: ChangePassword, me: SignedIn, req: Request, res: Response, db: DB
):
    confirm_password(req, me, data.current_password)
    check(
        data.new_password != data.current_password, "Choose a different password", 422
    )
    revoke(db, me)
    me.password_hash = hasher.hash(data.new_password)
    login_session(db, res, me)
    return {"ok": True}


@router.post("/forgot", status_code=202)
def forgot(data: Address, req: Request, tasks: BackgroundTasks):
    limit(req, "forgot", 6)
    tasks.add_task(mail.send_code, data.email.lower(), "reset")
    return {"ok": True, "local_mail": config.MAIL_MODE == "local"}


@router.post("/reset")
def reset(data: Reset, req: Request, res: Response, db: DB):
    limit(req, "reset", 10)
    user = mail.consume(db, "reset", data.code.strip())
    revoke(db, user)
    user.password_hash = hasher.hash(data.new_password)
    user.verified = True
    clear_cookies(res)
    return {"ok": True}


@router.post("/verification", status_code=202)
def verification(me: SignedIn, req: Request, tasks: BackgroundTasks):
    limit(req, "verification", 6)
    tasks.add_task(mail.send_code, me.email, "verify")
    return {"ok": True}


@router.post("/verify", response_model=Account)
def verify(data: Confirmation, me: SignedIn, req: Request, db: DB):
    limit(req, "verify", 10)
    user = mail.consume(db, "verify", data.code.strip(), me.id)
    user.verified = True
    return user


@router.post("/close")
def close(data: CurrentPassword, me: SignedIn, req: Request, res: Response, db: DB):
    from .membership import close_account

    confirm_password(req, me, data.current_password)
    close_account(db, me)
    revoke(db, me)
    clear_cookies(res)
    return {"ok": True}
