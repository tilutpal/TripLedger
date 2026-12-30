"""Transactional mail. Local mail never leaves the private development directory."""

import hashlib
import logging
import secrets
import smtplib
import ssl
from datetime import timedelta
from email.message import EmailMessage

from sqlalchemy import delete, select

from . import config
from .db import Sessions, check
from .models import AccountToken, User, now

log = logging.getLogger(__name__)


def digest(raw):
    return hashlib.sha256(raw.encode()).hexdigest()


def deliver(email, kind, code):
    subject, instruction = {
        "reset": (
            "Reset your password",
            "On the password reset screen enter this code within 20 minutes. If you did not ask for a reset, ignore this message.",
        ),
        "verify": (
            "Verify your email",
            "Enter this code in your TripLedger profile within 20 minutes.",
        ),
        "invite": (
            "Trip invitation",
            "In TripLedger, sign in with this verified email and enter this code under Join a trip within 72 hours.",
        ),
    }[kind]
    message = EmailMessage()
    message["From"] = config.MAIL_FROM or "local@tripledger.invalid"
    message["To"] = email
    message["Subject"] = "TripLedger | " + subject
    message.set_content(f"{instruction}\n\n{code}\n\nKeep this code private.")
    try:
        if config.MAIL_MODE == "local":
            folder = config.DATA / "mail"
            folder.mkdir(mode=0o700, exist_ok=True)
            path = folder / (
                now().strftime("%Y%m%d-%H%M%S-%f")
                + "-"
                + kind
                + "-"
                + secrets.token_hex(5)
                + ".eml"
            )
            path.write_bytes(message.as_bytes())
            path.chmod(0o600)
        else:
            with smtplib.SMTP(config.SMTP_HOST, config.SMTP_PORT, timeout=10) as smtp:
                smtp.starttls(context=ssl.create_default_context())
                smtp.login(config.SMTP_USER, config.SMTP_PASSWORD)
                smtp.send_message(message)
    except (OSError, smtplib.SMTPException, ValueError):
        log.error("Mail delivery failed for %s. Check the configured transport.", kind)
        return False
    return True


def send_code(email, kind):
    # Background lookup keeps the public reset response independent of account existence.
    with Sessions.begin() as db:
        if db.get_bind().dialect.name == "sqlite":
            db.connection().exec_driver_sql("BEGIN IMMEDIATE")
        user = db.scalar(
            select(User).filter_by(email=email, closed=False).with_for_update()
        )
        if not user or kind == "verify" and user.verified:
            return
        db.execute(delete(AccountToken).filter_by(user_id=user.id, kind=kind))
        code = secrets.token_urlsafe(32)
        db.add(
            AccountToken(
                user_id=user.id,
                kind=kind,
                digest=digest(code),
                expires=now() + timedelta(minutes=20),
            )
        )
    deliver(email, kind, code)


def consume(db, kind, code, uid=None):
    invalid = "Invalid or expired code. Request another."
    query = select(AccountToken).filter_by(kind=kind, digest=digest(code))
    user_id = db.scalar(query.with_only_columns(AccountToken.user_id))
    check(user_id and (uid is None or uid == user_id), invalid, 400)
    user = db.scalar(
        select(User)
        .filter_by(id=user_id, closed=False)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    token = db.scalar(query.with_for_update())
    check(user and token and token.expires > now(), invalid, 400)
    db.delete(token)
    db.flush()
    return user
