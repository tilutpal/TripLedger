# Testing TripLedger

Use the root virtual environment and the frontend lockfile from the [installation guide](README.md). No container is required for the local suite. Tests should run in a normal development session with loopback available.

## Commands from the workspace root

```powershell
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\alembic.exe -c backend\alembic.ini check
Set-Location backend
..\.venv\Scripts\python.exe -m pytest -q
Set-Location ..
npm.cmd --prefix frontend test
npm.cmd --prefix frontend run build
npm.cmd --prefix frontend run e2e
```

Pytest defaults to its own UUID directory under .local/tests and overrides the regular database, cookie, mail, Redis and signing settings before importing the app. Alembic upgrades the empty test database, checks for drift, downgrades it and upgrades again before the first test. The fixture copies a seeded SQLite ledger into the selected database, verifies the split, suggested settlement and next user ID, then rolls back. Playwright starts a separate migrated SQLite database under .local/browser, API on 8191 and Vite on 5191, with a real browser and separate user contexts. Browser artifacts, local test databases and email previews are ignored by Git.

The GitHub Actions runner uses its installed Chrome with `TRIPLEDGER_BROWSER_CHANNEL=chrome`. To use that configuration locally, set the same environment variable before running the browser tests. Chrome's sandbox stays enabled. On Windows, the default configuration also detects Chrome or Edge.

When system Chrome and Edge are absent, leave the channel variable unset and install the Playwright browser for the project. Use the same browser path for the test run.

```powershell
$env:PLAYWRIGHT_BROWSERS_PATH = Join-Path $PWD '.cache\browsers'
.\frontend\node_modules\.bin\playwright.cmd install chromium
npm.cmd --prefix frontend run e2e
```

## PostgreSQL and Redis

The portable test runner looks for PostgreSQL under `.cache/pg17/pgsql`. Binaries are excluded from Git. Supply a trusted PostgreSQL distribution including its libraries and share directory. On Windows, see the [EDB binaries](https://www.enterprisedb.com/download-postgresql-binaries). Verify the archive against the publisher's checksum. Set PG_BIN to the absolute path of its bin directory if using a different location. Run from the root as a normal user.

```powershell
.\.venv\Scripts\python.exe backend\test_postgres.py
```

This helper initializes a fresh cluster under `.local/pg-tests` on a temporary 127.0.0.1 port with a random password. It runs the API suite, takes a database and media snapshot, restores the SQL dump into a second database, compares expense counts and totals and stops the server. Test artifacts remain in the ignored directory. No existing PostgreSQL service is needed.

For a separately provisioned test service, set TRIPLEDGER_TEST_POSTGRES to a postgresql+psycopg URL pointing at an empty database named tripledger_test on 127.0.0.1 and run the usual Pytest command. This path leaves the database populated. It skips the portable runner's dump and restore. Only use disposable databases.

Worker tests default to fakeredis. Optionally set TRIPLEDGER_TEST_REDIS to a dedicated test Redis 7 instance. The worker tests use isolated stream names. The [CI workflow](.github/workflows/checks.yml) also defines a [Compose smoke test](RELEASE_GUIDE.md#staging-checklist) with a real API and worker. These checks need a Docker host.

## Coverage

| Suite | What is exercised |
|---|---|
| Pytest workflows | Register, refresh, logout, origin rejection, invitations, role changes, archive/restore, day edits and order, conflict rejection, wrong-trip denial, four concurrent retries plus four independent expenses, settlement recalculation, chat permissions/history/events, report updates, WebM validation and a Redis-compatible test double |
| Pytest boundaries | Expired JWT and replayed refresh denial, scope mismatches, metadata and size checks, invite throttling and safe import into a second empty schema |
| Accounts and operations | Verification and reset code reuse, session revocation, email-bound invitations, ownership transfer, departure, removal and socket closure, account closure, public configuration checks, abandoned jobs and retry limits |
| Vitest and Testing Library | Currency precision, totals, balances, invalid custom shares, server error recovery |
| Playwright | Desktop and phone layout, registration, login, profile, verification, password change and recovery, closure, logout, keyboard submission, session refresh, private join, shared itinerary, equal/exact/percentage bills, receipt, settlement, two-way chat, gallery, completion, PDF signature, transfer and departure |
| axe-core | Automated WCAG A/AA checks on landing, registration, profile and balances. Broader keyboard, assistive technology and other pages need manual coverage. |

The 10.00 equal, exact and percentage bills in the browser workflow allocate 5.00, 6.00 and 8.00 respectively to Sam. The test expects Sam to owe Noor 19.00. Allocation tests cover small amounts and groups up to 29 members. Counters, notifications and private resources are tested without payment services.

## Further verification

On a staging stack run the migration and cutover checks in [the developer guide](DEVELOPMENT_GUIDE.md). Run two API processes sharing Redis, verify the same group sees each update, and confirm rate limits apply across processes. Stop the worker, queue media, restart it and verify previews. Use separate clients to edit the same bill version and ensure only one succeeds. Check that ledger totals agree after PostgreSQL restart. Test WebSocket origin rejection, contacts with duplicate display names, thumbnail rendering after process interruption, international PDF characters, phone keyboards and long reports.

The regression test loads 26 expenses and checks the first 25 with at most eight SELECTs including authentication. It verifies share totals and the next page. For performance testing, measure latency on groups with many expenses, messages and trips. The dashboard computes each trip's ledger independently. High-volume load testing remains future work. No throughput or compliance claim is implied.
