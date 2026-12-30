"""Optional shared counters and a bounded, single-process development adapter."""

from threading import Lock
from time import time
from uuid import uuid4

from redis import Redis

from .config import REDIS
from .db import check

client = (
    Redis.from_url(
        REDIS,
        decode_responses=True,
        protocol=2,
        socket_timeout=3,
        socket_connect_timeout=3,
    )
    if REDIS
    else None
)
values = {}
lock = Lock()


def store(key, value, ttl):
    if client:
        client.setex(key, ttl, value)
    else:
        with lock:
            if len(values) >= 5000:
                values.pop(next(iter(values)))
            values[key] = (value, time() + ttl)


def read(key):
    if client:
        return client.get(key)
    with lock:
        value, expires = values.get(key, (None, 0))
        if expires < time():
            values.pop(key, None)
            return None
        return value


def limit(request, action, n=15):
    ip = request.client.host if request.client else "local"
    key = f"limit:{action}:{ip}:{int(time()) // 60}"
    if client:
        count, _ = client.pipeline().incr(key).expire(key, 65).execute()
    else:
        with lock:
            if len(values) > 5000:
                for k in list(values):
                    if values[k][1] < time():
                        values.pop(k)
            count = values.get(key, (0, 0))[0] + 1
            values[key] = (count, time() + 65)
    check(count <= n, "Please wait a minute before trying again", 429)


def notify(db, tid):
    # Send opaque change tokens only. Clients always re-read authorized data.
    db.info.setdefault("committed", []).append(
        lambda: store(f"trip:{tid}", uuid4().hex, 86400)
    )
