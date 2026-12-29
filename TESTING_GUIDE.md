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

Pytest initializes its own UUID directory under .local/tests and overrides external database, cookie, Redis and signing settings before importing the app. Alembic upgrades that database, checks for drift, and downgrades it at teardown. The suite does not downgrade the user's database. Playwright starts a separate migrated SQLite database under .local/browser, API on 8191 and Vite on 5191, with a real browser and separate user contexts. Browser artifacts and local test databases are ignored by Git.

When system Chrome and Edge are absent, install the Playwright browser for the project. Use the same browser path for the test run.

```powershell
$env:PLAYWRIGHT_BROWSERS_PATH = Join-Path $PWD '.cache\browsers'
.\frontend\node_modules\.bin\playwright.cmd install chromium
npm.cmd --prefix frontend run e2e
```

## Coverage

| Suite | What is exercised |
|---|---|
| Pytest workflows | Register, refresh, logout, origin rejection, invitations, role changes, archive/restore, day edits and order, conflict rejection, wrong-trip denial, four concurrent retries plus four independent expenses, settlement recalculation, chat permissions/history/events, report updates, WebM validation and a Redis-compatible test double |
| Pytest boundaries | Expired JWT and replayed refresh denial, scope mismatches, metadata and size checks, invite throttling and safe import into a second empty schema |
| Vitest and Testing Library | Currency precision, totals, balances, invalid custom shares, server error recovery |
| Playwright | Desktop and phone layout, registration, login, profile, logout, keyboard submission, session refresh, private join, shared itinerary, equal/exact/percentage bills, receipt, settlement, two-way chat, gallery, completion and PDF signature |
| axe-core | Automated WCAG A/AA checks on landing, registration, profile and balances. Broader keyboard, assistive technology and other pages need manual coverage. |

The 10.00 equal, exact and percentage bills in the browser workflow allocate 5.00, 6.00 and 8.00 respectively to Sam. The test expects Sam to owe Noor 19.00. Allocation tests cover small amounts and groups up to 29 members. Counters, notifications and private resources are tested without payment services.

## Further verification

On a staging stack run the migration and cutover checks in [the developer guide](DEVELOPMENT_GUIDE.md). Run two API processes sharing Redis, verify the same group sees each update, and confirm rate limits apply across processes. Stop the worker, queue media, restart it and verify previews. Use separate clients to edit the same bill version and ensure only one succeeds. Check that ledger totals agree after PostgreSQL restart. Test WebSocket origin rejection, contacts with duplicate display names, thumbnail rendering after process interruption, international PDF characters, phone keyboards and long reports.

The regression test loads 26 expenses and checks the first 25 with at most eight SELECTs including authentication. It verifies share totals and the next page. For performance testing, measure latency on groups with many expenses, messages and trips. The dashboard computes each trip's ledger independently. High-volume load testing remains future work. No throughput or compliance claim is implied.
