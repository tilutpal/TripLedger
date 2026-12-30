# Project status

## Local handover

**API 1.1.0** — The demo runs with SQLite, a single FastAPI process and Vite. This page records local and hosted verification. See [GitHub Actions](https://github.com/tilutpal/TripLedger/actions) for results by commit. Before inviting real users, complete the [staging checklist and owner decisions](RELEASE_GUIDE.md).

Python 3.13.1, Node.js 26.15.1, npm 11.21.3 and Git 2.55.0 were available. PostgreSQL initially lacked an installed service. A portable PostgreSQL 17.12 distribution was verified against [EDB's published checksum](https://get.enterprisedb.com/postgresql/postgresql-17.12-4-windows-x64-binaries.zip.sha256) and used for isolated tests. Its binaries remain in the ignored workspace cache. The test cluster is stopped. Docker and Redis are unavailable locally.

Use the [quick start](README.md) to launch or display the two local demo credentials. [Development and migration](DEVELOPMENT_GUIDE.md) documents each fallback, configuration, backups, data transfer, rollback and production follow-up. [Architecture](ARCHITECTURE.md) explains the decisions, including integer rounding and the settlement algorithm.

### Work delivered

- Added SQLAlchemy models and two Alembic revisions for 17 application tables. Set up project-local Python and JavaScript dependencies, a launcher and development fixtures. Backed up the local database and media before upgrading to b9e6ca2c8210.
- Implemented registration, token rotation, protected routes, logout, profile changes, throttling, email verification, password change and recovery, and account closure. By default, emails stay in the private local preview folder.
- Implemented invitations by code or verified email, trip roles, ownership transfer, departure, removal, archive and restore, notifications and activity history. Inactive memberships retain ledger history.
- Implemented shared day planning, travel details, editing, reordering, status, overlap warnings, member estimates and budget feedback.
- Implemented receipt uploads, expense history, participant selection and three split modes, version checks, duplicate prevention, balance calculation, recommended obligations and manual settlement recording. No money is transferred.
- Added SQL-backed chat with trip-scoped WebSocket refreshes, pagination, reconnection and unread cursors. Added private gallery uploads, metadata cleanup, protected downloads and background previews.
- Built the 13 requested React views, charts, automatic summary regeneration, PDF export, container definitions and documentation. The user can see the actual UI in [desktop](docs/screenshots/overview.png) and [mobile](docs/screenshots/itinerary.png) captures.
- Added configuration checks for public use, request timing, a backup helper, worker retries and a [GitHub Actions workflow](.github/workflows/checks.yml) for automated testing. The workflow has no deployment step.

### Executed checks

| Check | Result |
|---|---|
| Pytest | All 27 passed on SQLite and all 27 passed on PostgreSQL, including concurrent writes, isolation, account and access changes, attachments, video, settlement invariants and report refresh |
| Vitest and React Testing Library | 4 passed |
| Playwright | 4 passed in Chrome, including desktop and phone-sized contexts, the account lifecycle, two-user trip planning, ownership transfer and departure |
| Accessibility | axe-core passed on landing, registration, profile and balances. Tested Escape and Enter, reviewed phone and desktop captures. |
| Database | Both engines passed upgrade, drift check, isolated downgrade, re-upgrade, and a seeded SQLite transfer with balance and next-ID checks. A PostgreSQL dump restored into a second database with matching expense count and sum. |
| Backup | Verified the PostgreSQL test snapshot manifest and SQLite integrity. The sandbox owns the first pre-upgrade snapshot. A separate post-upgrade snapshot under the Windows user account passed checksum, row count and ledger total checks. |
| Tooling | pip check, Ruff on app, tests and launch helpers, Prettier and Vite production build passed |
| Runtime | Direct launcher, API 1.1.0, health and both sample logins passed on loopback. Both saw the shared EUR 155.01 bill. |
| Service integration | Ran the smoke script with Vite, SQLite, a TCP fakeredis server and a separate worker. WebSocket, messaging, preview generation, PDF and logout checks passed. SMTP ordering and sanitized failure logs were checked with a mock. |
| Hosted services | The [GitHub Actions services job](https://github.com/tilutpal/TripLedger/actions/runs/52742496821/job/163238960162) passed with PostgreSQL 17 and Redis 7. It built the Docker images, started the six-service Compose stack and verified login, WebSocket updates through nginx, thumbnail processing, PDF generation and logout. |

During verification the upload-size middleware incorrectly rejected bodyless DELETE requests. Fixing the request handling restored authorization and deletion tests. Browser verification also identified conflicting redirects after logout. Logout now clears the current view through a full landing-page navigation, and login restores a validated internal destination. A page of expenses now fetches shares and receipts in two batched queries. The performance regression test limits SELECTs to eight including authorization for 25 bills.

During the two-user browser run, the server logged a WebSocket disconnect during a departure. The handler now reads disconnect events between refresh checks. A regression test confirms that a removed member's open connection closes with code 4403. Tests also confirmed that account closure removes personal uploads and refreshes the completed report while retaining receipts and balances.

### Open verification and limitations

| Area | Evidence and remaining work |
|---|---|
| PostgreSQL and transfer | Rehearse the exact production dataset, role permissions, persistent volumes and backup recovery in staging. The local rehearsal used test records. |
| Redis and worker | Real Redis passed tests for abandoned jobs and three-failure handling. Check Redis restarts, multiple API replicas, and worker interruptions during uploads in staging. |
| Docker | The hosted stack passed its smoke test. Verify long-term volume persistence, HTTPS ingress, service restarts and rollback on the intended deployment host. |
| Browser and media | Only Chrome tested. Real WebM upload tested in Pytest and image upload in Chrome. Test MP4 variants and device-specific playback. PDF uses built-in fonts with limited Unicode coverage. |
| Operational limits | One local API process, synchronous summary regeneration, one trip currency, 366 days maximum and 100 itinerary entries per day. No live travel verification. Local time labels do not convert time zones. |
| Production readiness | Verify SMTP delivery, HTTPS, managed secrets, proxy trust, off-host backups, monitoring, dependency review, load testing and broader accessibility and security coverage. Review data retention and privacy with the owner. Starlette's test client emitted an httpx deprecation warning. |

### Agentic AI contribution

The product owner supplied the requirements and approved the temporary local stack. Codex implemented the architecture, models, migrations, backend and frontend code, tests, local scaffolding, demo accounts, container definitions, documentation and checkpoints. Codex ran and reviewed the local tests, browser captures and fixes. The coastal artwork was generated with the image generation tool. This handover does not represent independent human code review or certification. Use [the interview guide](INTERVIEW_GUIDE.md) to study and extend the code.
