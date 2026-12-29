import logging

from .runtime import client
from .storage import thumbnail


def run():
    if not client:
        raise RuntimeError("REDIS_URL is required for the separate worker")
    while True:
        entry = client.brpop("thumbnails", timeout=1)
        if not entry:
            continue
        _, key = entry
        try:
            thumbnail(key)
        except Exception:
            logging.getLogger(__name__).exception("Thumbnail generation failed")


if __name__ == "__main__":
    run()
