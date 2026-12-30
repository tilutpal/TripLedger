"""Run the API tests on an isolated loopback PostgreSQL cluster, then stop it."""

import os
import secrets
import socket
import subprocess
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]


def main():
    binary = Path(os.getenv("PG_BIN", ROOT / ".cache" / "pg17" / "pgsql" / "bin"))
    directory = ROOT / ".local" / "pg-tests" / uuid4().hex
    directory.mkdir(parents=True)
    password = secrets.token_hex(32)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    toolsuffix = ".exe" if os.name == "nt" else ""

    def cmd(name, *args, **opts):
        return subprocess.run(
            [str(binary / (name + toolsuffix)), *args], check=True, **opts
        )

    data = directory / "data"
    with NamedTemporaryFile(dir=directory, delete_on_close=False) as pw:
        pw.write((password + "\n").encode())
        pw.close()
        cmd(
            "initdb",
            "-D",
            data,
            "-U",
            "ledger",
            "--pwfile=" + pw.name,
            "--auth=scram-sha-256",
            "--encoding=UTF8",
            "--locale=C",
        )
    cmd(
        "pg_ctl",
        "-D",
        data,
        "-l",
        directory / "postgres.log",
        "-o",
        f"-h 127.0.0.1 -p {port}",
        "-w",
        "start",
    )
    try:
        cmd(
            "createdb",
            "-h",
            "127.0.0.1",
            "-p",
            str(port),
            "-U",
            "ledger",
            "tripledger_test",
            env={**os.environ, "PGPASSWORD": password},
        )
        env = {
            **os.environ,
            "PG_BIN": str(binary),
            "TRIPLEDGER_BACKUP_CHECK": str(directory / "backup"),
            "TRIPLEDGER_TEST_POSTGRES": f"postgresql+psycopg://ledger:{password}@127.0.0.1:{port}/tripledger_test",
        }
        status = subprocess.run(
            [sys.executable, "-m", "pytest", "tests", "--tb=short", "-q", "-x"],
            env=env,
            cwd=ROOT / "backend",
            check=False,
        ).returncode
        if status == 0:
            restore_env = {
                **os.environ,
                "PGHOST": "127.0.0.1",
                "PGPORT": str(port),
                "PGUSER": "ledger",
                "PGPASSWORD": password,
            }
            cmd("createdb", "restore_check", env=restore_env)
            cmd(
                "pg_restore",
                "--exit-on-error",
                "-d",
                "restore_check",
                directory / "backup" / "ledger.dump",
                env=restore_env,
            )
            totals = []
            for name in ("tripledger_test", "restore_check"):
                totals.append(
                    cmd(
                        "psql",
                        "-X",
                        "-d",
                        name,
                        "-Atc",
                        "SELECT count(*),sum(amount) FROM expenses",
                        env=restore_env,
                        capture_output=True,
                    ).stdout
                )
            if totals[0] != totals[1] or totals[0].startswith(b"0|"):
                raise RuntimeError("Restored totals differ")
            print("PostgreSQL dump restored. Expense counts and totals match.")
        return status
    finally:
        cmd("pg_ctl", "-D", data, "-m", "fast", "-w", "stop")


if __name__ == "__main__":
    sys.exit(main())
