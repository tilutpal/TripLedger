"""Create and validate a private database + media snapshot while writes are paused."""

import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from app.config import DATA, URL
from sqlalchemy.engine import make_url


def pg_tool(name):
    base = os.getenv("PG_BIN")
    return str(Path(base) / name) if base else name


def snapshot(url, root: Path, destination: Path):
    destination.mkdir(mode=0o700, parents=True, exist_ok=False)
    parsed = make_url(url)
    if parsed.get_backend_name() == "sqlite":
        source = Path(parsed.database).resolve()
        if not source.is_file():
            raise RuntimeError("No SQLite file to back up")
        path = destination / "ledger.sqlite"
        with (
            sqlite3.connect(source.as_uri() + "?mode=ro", uri=True) as src,
            sqlite3.connect(path) as dst,
        ):
            src.backup(dst)
            if (
                dst.execute("PRAGMA integrity_check").fetchone() != ("ok",)
                or dst.execute("PRAGMA foreign_key_check").fetchone()
            ):
                raise RuntimeError("SQLite backup integrity check failed")
            expected = {n for (n,) in dst.execute("SELECT filename FROM media")}
        src.close()
        dst.close()
        for key in expected:
            if Path(key).name != key or not (root / "media" / key).is_file():
                raise RuntimeError("Media referenced by the database is missing")
    elif parsed.get_backend_name() == "postgresql":
        from psycopg import connect
        from psycopg.conninfo import conninfo_to_dict

        dsn = parsed.set(drivername="postgresql").render_as_string(hide_password=False)
        params = conninfo_to_dict(dsn)
        env = {
            **os.environ,
            **{
                "PG" + k.upper(): v
                for k, v in params.items()
                if k
                in {
                    "user",
                    "password",
                    "host",
                    "port",
                    "sslmode",
                    "sslrootcert",
                    "sslcert",
                    "sslkey",
                }
            },
        }
        if set(params) - {
            "user",
            "password",
            "host",
            "port",
            "sslmode",
            "sslrootcert",
            "sslcert",
            "sslkey",
            "dbname",
        }:
            raise ValueError(
                "Unsupported connection options. Use managed backups for this database."
            )
        with connect(dsn) as conn:
            if any(
                Path(k).name != k or not (root / "media" / k).is_file()
                for (k,) in conn.execute("SELECT filename FROM media")
            ):
                raise RuntimeError("Media referenced by the database is missing")
        path = destination / "ledger.dump"
        subprocess.run(
            [
                pg_tool("pg_dump"),
                "--no-password",
                "-Fc",
                "-f",
                path,
                "-d",
                parsed.database,
            ],
            env=env,
            check=True,
        )
        subprocess.run(
            [pg_tool("pg_restore"), "--list", path],
            check=True,
            stdout=subprocess.DEVNULL,
        )
    else:
        raise ValueError("Unsupported database")
    source_media = root / "media"
    if source_media.exists():
        if any(
            item.is_symlink() or not item.is_file() for item in source_media.iterdir()
        ):
            raise RuntimeError("Unexpected media entry")
        shutil.copytree(source_media, destination / "media")
    else:
        (destination / "media").mkdir()
    files = {}
    for file in (p for p in destination.rglob("*") if p.is_file()):
        with file.open("rb") as stream:
            files[file.relative_to(destination).as_posix()] = hashlib.file_digest(
                stream, "sha256"
            ).hexdigest()
    (destination / "manifest.json").write_text(
        json.dumps(files, indent=2), encoding="utf8"
    )
    return destination


if __name__ == "__main__":
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid4().hex[:8]
    print(snapshot(URL, DATA, DATA / "backups" / stamp))
