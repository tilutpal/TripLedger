import logging
from uuid import uuid4

from redis.exceptions import ResponseError

from .runtime import client
from .storage import thumbnail

STREAM = "tripledger:thumbnails"
GROUP = "preview-workers"
FAILED = "tripledger:failed"
HEARTBEAT = "tripledger:worker"


def prepare(redis):
    try:
        redis.xgroup_create(STREAM, GROUP, id="0", mkstream=True)
    except ResponseError as exc:
        if "BUSYGROUP" not in str(exc):
            raise


def process(redis, worker, *, lease=60000, wait=1000):
    """Claim abandoned tasks before reading new entries. Ack only after work."""
    redis.setex(HEARTBEAT, 90, "ready")
    pending = redis.xautoclaim(STREAM, GROUP, worker, lease, "0-0", count=1)[1]
    if not pending:
        batch = redis.xreadgroup(GROUP, worker, {STREAM: ">"}, count=1, block=wait)
        if not batch:
            return False
        pending = batch[0][1]
    message_id, task = pending[0]
    pipe = redis.pipeline()
    try:
        thumbnail(task["key"])
    except Exception:
        attempts = int(task.get("attempts", 0)) + 1
        logging.getLogger(__name__).exception("Thumbnail attempt %d failed", attempts)
        pipe.xadd(
            FAILED if attempts >= 3 else STREAM, {**task, "attempts": str(attempts)}
        )
    pipe.xack(STREAM, GROUP, message_id)
    pipe.xdel(STREAM, message_id)
    pipe.execute()
    return True


def run():
    if not client:
        raise RuntimeError("REDIS_URL is required for the separate worker")
    prepare(client)
    worker = uuid4().hex
    while True:
        process(client, worker)


if __name__ == "__main__":
    run()
