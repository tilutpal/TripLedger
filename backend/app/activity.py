from fastapi.encoders import jsonable_encoder
from sqlalchemy import select

from .models import Audit, Member, Notification
from .runtime import notify


def changed(db, trip, me, action, target=None, details=None, report=True):
    log = Audit(
        trip_id=trip.id,
        user_id=me.id,
        action=action,
        target=target,
        details=jsonable_encoder(details),
    )
    db.add(log)
    db.flush()
    for uid in db.scalars(
        select(Member.user_id)
        .filter_by(trip_id=trip.id, active=True)
        .where(Member.user_id != me.id)
    ):
        db.add(Notification(user_id=uid, audit_id=log.id))
    if trip.completed and report:
        from .reports import regenerate

        regenerate(db, trip)
    notify(db, trip.id)
