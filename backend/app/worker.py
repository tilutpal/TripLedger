import logging

from .runtime import client
from .storage import thumbnail


def run():
    if not client:
        raise RuntimeError("REDIS_URL is required for the separate worker")
    while True:
        _, key = client.brpop("thumbnails")
        try:
            thumbnail(key)
        except Exception:
            logging.exception("Thumbnail generation failed")


if __name__ == "__main__":
    run()
