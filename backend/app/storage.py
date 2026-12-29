"""Private storage and metadata removal. No original names enter the store."""

from io import BytesIO
from pathlib import Path
from uuid import uuid4

import av
from PIL import Image, ImageOps

from .config import DATA
from .db import check


class LocalStore:
    def __init__(self, base):
        self.base = base.resolve()
        self.base.mkdir(parents=True, exist_ok=True)

    def path(self, key):
        p = (self.base / key).resolve()
        if p.parent != self.base:
            raise ValueError("Invalid object key")
        return p

    def save(self, key, b):
        self.path(key).write_bytes(b)

    def delete(self, key):
        self.path(key).unlink(missing_ok=True)
        self.path(key + ".thumb.jpg").unlink(missing_ok=True)


store = LocalStore(DATA / "media")
IMAGE_MAX = 8 * 1024**2
VIDEO_MAX = 40 * 1024**2


def sanitize(file, photo_only):
    ext = Path(file.filename or "").suffix.lower()
    video = ext in (".mp4", ".webm")
    check(not video or not photo_only, "Select a photo", 422)
    types = {
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".png": "image/png",
        ".webp": "image/webp",
        ".mp4": "video/mp4",
        ".webm": "video/webm",
    }
    check(
        ext in types and file.content_type == types[ext],
        "Choose JPG, PNG, WebP, MP4 or WebM",
        415,
    )
    size = VIDEO_MAX if video else IMAGE_MAX
    data = file.file.read(size + 1)
    check(0 < len(data) <= size, "Empty or oversized file", 413)
    out = BytesIO()
    try:
        if video:
            # Remux only whitelisted audio/video streams. Drop all metadata and attachments.
            fmt = ext[1:]
            if (
                fmt == "mp4"
                and data[4:8] != b"ftyp"
                or fmt == "webm"
                and data[:4] != b"\x1aE\xdf\xa3"
            ):
                raise ValueError
            with av.open(
                BytesIO(data),
                format="mov" if fmt == "mp4" else "matroska",
                options={"protocol_whitelist": "file"},
            ) as source:
                if len(source.streams.video) != 1:
                    raise ValueError
                v = source.streams.video[0]
                if (
                    not 0
                    < v.codec_context.width * v.codec_context.height
                    <= 4096 * 2160
                    or v.codec_context.name not in ("h264", "vp8", "vp9", "av1")
                ):
                    raise ValueError
                with av.open(out, mode="w", format=fmt) as dest:
                    streams = {}
                    for s in source.streams:
                        if s.type == "video" or (
                            s.type == "audio"
                            and s.codec_context.name in ("aac", "opus", "vorbis")
                        ):
                            streams[s.index] = dest.add_stream_from_template(s)
                            streams[s.index].metadata.clear()
                    for packet in source.demux():
                        if packet.stream.index in streams and packet.dts is not None:
                            packet.stream = streams[packet.stream.index]
                            dest.mux(packet)
            with av.open(
                BytesIO(out.getvalue()), format="mov" if fmt == "mp4" else "matroska"
            ) as test:
                next(test.decode(video=0))
            mime = types[ext]
        else:
            with Image.open(BytesIO(data), formats=["JPEG", "PNG", "WEBP"]) as img:
                if (
                    img.width * img.height > 20000000
                    or img.get_format_mimetype() != types[ext]
                ):
                    raise ValueError
                clean = ImageOps.exif_transpose(img).convert("RGB")
                clean.info.clear()
                clean.save(out, format="JPEG", quality=91)
            ext, mime = ".jpg", "image/jpeg"
    except (
        ValueError,
        OSError,
        StopIteration,
        SyntaxError,
        Image.DecompressionBombError,
        av.error.FFmpegError,
    ):
        check(False, "Invalid or unsupported media content", 415)
    return uuid4().hex + ext, mime, out.getvalue()


def thumbnail(key):
    path = store.path(key)
    if not path.is_file():
        return
    if key.endswith(".jpg"):
        with Image.open(path) as img:
            img.thumbnail((680, 540))
            small = img.convert("RGB")
    else:
        with av.open(str(path)) as source:
            small = next(source.decode(video=0)).to_image()
            small.thumbnail((680, 540))
    result = BytesIO()
    small.save(result, "JPEG", quality=84)
    if path.exists():
        store.save(key + ".thumb.jpg", result.getvalue())
