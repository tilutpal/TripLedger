# Development and migration

## Local workflow

The root [README](README.md) covers installation. The normal launcher is `.\.venv\Scripts\python.exe run.py`. It starts the API and Vite on IPv4 loopback and checks migrations. For independent hot reload use two terminals from the repository root.

```powershell
.\.venv\Scripts\alembic.exe -c backend\alembic.ini upgrade head
.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000 --reload --reload-dir backend
```

```powershell
npm.cmd --prefix frontend run dev
```

The frontend is [http://127.0.0.1:5173](http://127.0.0.1:5173). Always use the same hostname across tabs for cookies. Stop existing processes before starting another copy. Using the virtual environment's Python directly and invoking npm.cmd avoids PowerShell script activation and execution-policy changes. The dependency lock was produced on Windows. Docker constrains the runtime dependencies to the same versions while allowing platform-dependent wheels.

## Temporary choices and replacements

| Local choice | Consequence | Intended path |
|---|---|---|
| SQLite file .local/ledger.sqlite | Writers serialize, one API process recommended. FK enforcement and migrations are enabled. | Set DATABASE_URL to a postgresql+psycopg URL, migrate an empty schema, then load records if needed. |
| Locked in-process counters and cache | Per-minute rate windows, revision keys and short-lived PDF cache reset on restart. | Set REDIS_URL for shared keys with TTLs. |
| Trip change token in process memory | Sockets in separate API processes cannot coordinate. | Shared Redis versions allow all instances to see the same changes. Clients retrieve data from SQL. |
| FastAPI background tasks | Pending thumbnail jobs can be lost when the process exits. | Start the Redis Streams worker with a shared persistent media directory. |
| Local .eml files under .local/mail | Only the local developer can read the previews. Delivery is simulated. | Configure authenticated SMTP and test verification, recovery and email-bound invitations with a staging mailbox. |
| Public mode off | Local demos can skip email confirmation for most actions. | Set PUBLIC_MODE=1 with [production settings](RELEASE_GUIDE.md#required-settings-for-a-public-host) before opening access. |
| Private .local/media directory | Files are tied to this machine. | Mount a persistent volume for API and worker. Keep a separate media backup. |
| Generated .local/signing.key, HTTP loopback cookies | Development only. Protect the local directory and avoid exposing it through a web server. | Supply a strong JWT_SECRET, HTTPS, COOKIE_SECURE=1, and a narrow APP_ORIGINS allowlist. |
| Direct Vite and Uvicorn | Two user processes. | Compose builds the frontend, serves it with nginx and proxies HTTP and sockets to the API. |
| Demo users and generated passwords | Local fixtures in SQLite only. | Start a clean production database or migrate a reviewed source without test identities. |
| npm.cmd and direct Python paths | Works with restricted PowerShell. | No system-wide policy changes are needed. |

Keep `.local`, `.env`, caches, dependencies and test results private. Don't commit them. Fresh clones generate an independent key. Never use a VITE-prefixed variable for a secret.

## Configuration

The API reads the root .env file and prioritizes environment variables. Blank DATABASE_URL and REDIS_URL choose local behavior. DATA_DIR defaults to .local under the repository. Optional API_TARGET selects the backend used by the Vite development proxy. This is a process environment variable. The browser suite sets it independently.

Use a different random value for each secret. The following PowerShell creates a **new** local .env for Compose and refuses to overwrite an existing file. It does not print the secrets.

```powershell
.\.venv\Scripts\python.exe -c "import secrets,pathlib; f=pathlib.Path('.env').open('x'); print('JWT_SECRET='+secrets.token_hex(48), 'POSTGRES_PASSWORD='+secrets.token_hex(32),sep='\n',file=f);f.close()"
```

With an existing file, set those two variables independently using a password manager. Use hexadecimal for the database password so it embeds safely in a URL. Changed JWT keys invalidate existing tokens. Compose sets DATABASE_URL internally and uses REDIS_URL=redis://cache:6379/0. COMPOSE_ORIGINS defaults to the allowed loopback web origins on port 8080. For an external database, use a restricted role, protected network and TLS as appropriate. The examples only describe local staging.

## Fresh Docker stack

On a Docker-capable host with Compose v2, run from the root after configuring secrets.

```powershell
docker compose config --quiet
docker compose up --build -d
docker compose ps -a
Invoke-RestMethod http://127.0.0.1:8080/api/health
```

The db and cache services have no published ports. The migrate service should exit successfully after running Alembic. The API waits for migrations and Redis. The worker and web service wait for API health. The web service binds to loopback. Persistent volumes hold PostgreSQL, Redis and media. Use `docker compose down` to stop and retain named volumes. Rebuild and verify this configuration on a Docker host before relying on it.

## Migrate existing data

1. Stop all writers. Run `.\.venv\Scripts\python.exe backend\backup.py` and keep the [verified snapshot](RELEASE_GUIDE.md#recovery-and-operations) separate. Prepare a working copy of its ledger.sqlite and media folder under `.local/cutover`. The importer copies all accounts and password hashes, including demo users. Use a clean source for real deployment.
2. Bring both schemas to the same revision. In a fresh terminal set `$env:DATA_DIR = (Resolve-Path .\.local\cutover).Path` and `$env:DATABASE_URL = "sqlite:///" + ($env:DATA_DIR -replace '\\','/') + "/ledger.sqlite"`. Run `.\.venv\Scripts\alembic.exe -c backend\alembic.ini upgrade head`. In a separate terminal set DATABASE_URL and JWT_SECRET for an empty PostgreSQL database and run the same command. In each terminal run `.\.venv\Scripts\alembic.exe -c backend\alembic.ini check`.
3. With DATABASE_URL pointing at the migrated **empty** PostgreSQL destination, run the transfer using the upgraded SQLite copy. The helper checks revision equality, refuses populated destinations, inserts tables in dependency order, compares row counts, and advances PostgreSQL sequences. It skips sessions, invitations, verification and reset tokens. All users must sign in again and request fresh codes as needed.
4. Copy media contents into the destination DATA_DIR/media without changing keys. Keep the directory private and readable by API and worker. Exclude local signing and demo keys. Start the services with a fresh Redis namespace. No financial records are copied to Redis.
5. Compare counts, expense totals, member balances, recorded settlement history, report exports and sample downloads against the source. Test concurrent edits and websocket reconnects before reopening writes. Keep the original backup and retain the old configuration for rollback. If verification fails, leave the destination isolated and restart the untouched source. Reconcile any new writes before switching back.

For a conventional PostgreSQL target, the helper takes a path to a SQLite file. Have the destination URL and key set in the environment first.

```powershell
.\.venv\Scripts\python.exe backend\transfer.py .\.local\cutover\ledger.sqlite
```

For a fresh Compose target, the following is an alternative to the standard startup sequence. It mounts the source database file and media separately read-only. Ensure no source writers remain and verify the destination is empty before copying. Stop if any step fails.

```powershell
docker compose build
docker compose up -d --wait db cache
docker compose run --rm --no-deps migrate
$source = (Resolve-Path .\.local\cutover\ledger.sqlite).Path
$media = (Resolve-Path .\.local\cutover\media).Path
docker compose run --rm --no-deps -v "${source}:/source.sqlite:ro" api python transfer.py /source.sqlite
docker compose run --rm --no-deps -v "${media}:/source-media:ro" api python -c "import shutil; shutil.copytree('/source-media','/data/media')"
docker compose up -d
```

Do not copy a raw SQLite file into the PostgreSQL volume. Do not publish either service directly. A [local rehearsal](TESTING_GUIDE.md#postgresql-and-redis) copied seeded SQLite records to PostgreSQL and verified balances and generated IDs. Rehearse the exact data, service users and volume mounts in staging before cutover.

## Operating without Docker on the intended services

Provide DATABASE_URL in the form `postgresql+psycopg://USER:PASSWORD@HOST:5432/DB`, REDIS_URL for your private Redis instance and a signing secret. Configure DATA_DIR consistently between API and worker. Apply Alembic, launch the API and frontend, then run this in another terminal.

```powershell
Set-Location backend
..\.venv\Scripts\python.exe -m app.worker
```

For schema changes, edit the models, generate a new revision with `alembic -c backend/alembic.ini revision --autogenerate -m "short description"` from the root, inspect it, then test both dialects. Use the virtual environment executable. Never downgrade a populated deployment as a test.

## Operational follow-up

Follow the [release guide](RELEASE_GUIDE.md) for HTTPS, mail delivery, proxy trust, managed secrets, backup restoration, worker retries and monitoring. The Redis Streams worker can reclaim abandoned jobs. Inspect the failed stream and reconcile missing thumbnails after outages. Confirm rate limits reflect real client addresses behind any proxy. Test PDF fonts for the scripts you need and verify video codec support on target devices. No public deployment is configured.
