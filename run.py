"""Start the local API and development frontend from one terminal."""

import subprocess
import sys
import time
from pathlib import Path

root = Path(__file__).resolve().parent
backend = root / "backend"
frontend = root / "frontend"


def start():
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"], cwd=backend, check=True
    )
    processes = []
    try:
        processes.append(
            subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "uvicorn",
                    "app.main:app",
                    "--host",
                    "127.0.0.1",
                    "--port",
                    "8000",
                ],
                cwd=backend,
            )
        )
        processes.append(
            subprocess.Popen(["node", "node_modules/vite/bin/vite.js"], cwd=frontend)
        )
        while all(p.poll() is None for p in processes):
            time.sleep(0.5)
        raise SystemExit("A server stopped. Check the output above.")
    except KeyboardInterrupt:
        pass
    finally:
        for proc in processes:
            if proc.poll() is None:
                proc.terminate()
            proc.wait(timeout=10)


if __name__ == "__main__":
    start()
