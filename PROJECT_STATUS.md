# Project status

## Local handover

The project began in an empty C:\TripLedger workspace. The local implementation runs directly on Windows with SQLite, one FastAPI process and Vite. PostgreSQL, Docker, WSL and Redis were unavailable. No system software, machine-wide security changes, public deployments or Git pushes were performed.

Use the [quick start](README.md) to launch or display the two local demo credentials. [Development and migration](DEVELOPMENT_GUIDE.md) documents each fallback, configuration, backups, data transfer, rollback and production follow-up. [Architecture](ARCHITECTURE.md) explains the decisions, including integer rounding and the settlement algorithm.

### Work delivered

- Added SQLAlchemy models and an Alembic revision for 16 tables. Set up per-project Python and JavaScript dependencies, a single local launcher and development fixtures. The first empty Git initialization used the sandbox account and was preserved under .local/empty-init.git before initializing the user-owned repository.
- Implemented account registration, token rotation, protected routes, logout, profile changes, throttling, trip invitations, roles, archive/restore, notifications and activity history.
- Implemented shared day planning, travel details, editing, reordering, status, overlap warnings, member estimates and budget feedback.
- Implemented receipt uploads, expense history, participant selection and three split modes, version checks, duplicate prevention, balance calculation, recommended obligations and manual settlement recording. No money is transferred.
- Added SQL-backed chat with trip-scoped WebSocket refreshes, pagination, reconnection and unread cursors. Added private gallery uploads, metadata cleanup, protected downloads and background previews.
- Built the 13 requested React views, charts, automatic summary regeneration, PDF export, container definitions and documentation. The user can see the actual UI in [desktop](docs/screenshots/overview.png) and [mobile](docs/screenshots/itinerary.png) captures.

### Executed checks

| Check | Result |
|---|---|
| Pytest | 16 passed, including concurrent writes, isolation, attachments, video, settlement invariants and report refresh |
| Vitest and React Testing Library | 4 passed |
| Playwright | 3 passed in installed Chrome, including separate desktop and phone-sized browser contexts |
| Accessibility | axe-core passed on landing, registration, profile and balances. Tested Escape and Enter, reviewed phone and desktop captures. |
| Database | SQLite upgrade, drift check, isolated downgrade and copy checks passed. Offline PostgreSQL upgrade SQL generated. |
| Tooling | pip check, Ruff on app, tests and launch helpers, Prettier and Vite production build passed |
| Runtime | Direct launcher, both demo accounts, shared sample bill, health and API docs checked on loopback |
| Container definitions | Compose YAML parsed. Docker execution pending. |

During verification the upload-size middleware incorrectly rejected bodyless DELETE requests. Fixing the request handling restored authorization and deletion tests. Browser verification also identified conflicting redirects after logout. Logout now clears the current view through a full landing-page navigation, and login restores a validated internal destination. A page of expenses now fetches shares and receipts in two batched queries. The performance regression test limits SELECTs to eight including authorization for 25 bills.

### Open verification and limitations

| Area | Evidence and remaining work |
|---|---|
| PostgreSQL and transfer | No server or psql on the machine. Rehearse a transfer to empty PostgreSQL, compare ledger totals and test row locking under concurrent clients. SQLite tests cannot verify those semantics. |
| Redis and worker | No live service. A fakeredis test covers shared counters and cached revision values. Check real cross-process fan-out, queue recovery, Redis restart and media volume access. Thumbnail jobs currently have no automatic retry after pickup. |
| Docker | No Docker engine or Compose CLI. Build images, run the health checks and verify nginx WebSocket proxying, private volumes and restart behavior. |
| Browser and media | Only Chrome tested. Real WebM upload tested in Pytest and image upload in Chrome. Test MP4 variants and device-specific playback. PDF uses built-in fonts with limited Unicode coverage. |
| Operational limits | One local API process, synchronous summary regeneration, one trip currency, 366 days maximum and 100 itinerary entries per day. No live travel verification. Local time labels do not convert time zones. |
| Production readiness | Add durable job retries, backup rehearsal, HTTPS, secret management, proxy trust configuration, dependency review, load testing and a broader accessibility and security audit before public use. Starlette's test client emitted an httpx deprecation warning. |

### Agentic AI contribution

The product owner supplied the requirements and approved the temporary local stack. Codex implemented the architecture, models, migrations, backend and frontend code, tests, local scaffolding, demo accounts, container definitions, documentation and checkpoints. Codex ran and reviewed the local tests, browser captures and fixes. The coastal artwork was generated with the image generation tool. This handover does not represent independent human code review or certification. Use [the interview guide](INTERVIEW_GUIDE.md) to study and extend the code.
