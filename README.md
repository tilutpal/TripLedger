# TripLedger

Plan a group trip, divide shared costs and keep a private travel journal. Itineraries in chat, scattered receipts and changing plans make it hard to agree on who covered what. TripLedger gives the group one itinerary, one ledger and an exportable report. It never moves money.

For placement interviews, follow the [five-minute walkthrough](RELEASE_GUIDE.md#a-five-minute-portfolio-walkthrough). For a public launch, start with the [staging checklist](RELEASE_GUIDE.md#staging-checklist) and [verified results](PROJECT_STATUS.md).

![TripLedger landing page](docs/screenshots/landing.png)

See the [trip dashboard](docs/screenshots/overview.png) and [phone itinerary](docs/screenshots/itinerary.png) captured during the browser tests.

## Start on this Windows workspace

Python and JavaScript dependencies are already installed in this checkout. With PowerShell in `C:\TripLedger`, use the launcher when the servers are stopped.

```powershell
.\.venv\Scripts\python.exe run.py
```

Open [TripLedger](http://127.0.0.1:5173), [interactive API docs](http://127.0.0.1:8000/docs) or [health](http://127.0.0.1:8000/api/health). Use Ctrl+C in the launch terminal to stop both servers. Vite proxies HTTP and WebSockets. No administrator shell, activation script, Docker, database service, Redis or external API key is required.

### Try the shared sample trip

Run this in a second interactive terminal. It shows the locally generated passwords for **mira.demo@example.com** (owner) and **arun.demo@example.com** (member). On a fresh database it first creates their fictional trip. The two logins need separate browser profiles or a private window.

```powershell
.\.venv\Scripts\python.exe backend\demo.py
```

Passwords are hashed in SQL. The script derives the sample passwords using a random local key in the ignored `.local` directory. Keep that key private. Demo data is optional and restricted to the default SQLite database. Use a clean database for real users.

### Install on a fresh checkout

Tested on 64-bit Windows with Python 3.13 and Node 26. Use Python 3.13 and a recent Node 22.12+ or 24 release with npm. Use `npm.cmd` in restricted PowerShell. No execution-policy change is needed.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.lock
npm.cmd --prefix frontend ci
.\.venv\Scripts\python.exe run.py
```

On Linux or macOS, use `python3.13 -m venv .venv`, `.venv/bin/python` and `npm`. The launcher applies Alembic migrations before starting both processes. No environment file is needed for local defaults. To configure overrides, copy `.env.example` to `.env` without committing it.

## What you can do

- Create an account, verify an address, change or reset a password and close an account. By default, verification, invitation and recovery messages go to [local email previews](RELEASE_GUIDE.md#local-email-preview) in `.local/mail`. Keep them private.
- Create a trip with dates, destinations, currency, budget and optional cover. Invite a traveler by private code or verified address. Owners can grant administrator access, remove members and transfer ownership. Travelers can leave without losing their earlier shares from the group ledger.
- Select a day, add activities, record lodging or transit details, reorder items, review overlaps, and compare member estimates with the budget. Planned information comes from the group.
- Add receipts, choose a payer and split equally, by exact amount or by percentage. Inspect changes, personal shares, category totals, daily trends and member contributions.
- Review recommended transfers and record obligations already settled elsewhere. Recorded entries stay separate from suggestions.
- Exchange messages and upload private photos and short videos. Complete a trip to create its summary and download a PDF. Further changes regenerate the report. Archive a completed trip to make it read-only.

## Architecture and operation

React, JavaScript and Vite provide the interface. FastAPI runs a modular monolith using SQLAlchemy, Alembic, Argon2id, JWT cookies and WebSockets. Pillow and PyAV process uploads. ReportLab generates PDFs. SQL is the source of truth. SQLite and per-process state support local development. PostgreSQL, Redis, a thumbnail worker and nginx are defined for Docker Compose.

For a fresh Compose stack set independent random `JWT_SECRET` and hexadecimal `POSTGRES_PASSWORD` values in the ignored `.env`, then run `docker compose up --build` and open [the local web container](http://127.0.0.1:8080). See [setup and migration](DEVELOPMENT_GUIDE.md) before moving existing data.

## Verification

```powershell
Set-Location backend
..\.venv\Scripts\python.exe -m pytest -q
Set-Location ..
npm.cmd --prefix frontend test
npm.cmd --prefix frontend run build
npm.cmd --prefix frontend run e2e
```

Playwright uses installed Chrome or Edge on Windows. See [testing](TESTING_GUIDE.md) for browser installation, isolation and scope. See [status and handover](PROJECT_STATUS.md) for executed checks and unverified paths.

## Constraints and next steps

Use one local API process. The app supports one currency per trip and manually recorded settlements. Dates lock after the first activity until all activities are removed. There are no live travel feeds, exchange rates or payment integrations. Both SQLite and PostgreSQL passed local tests. The Docker stack, real Redis, SMTP delivery, HTTPS proxy and recovery on the deployment host still need staging checks.

- [Architecture and settlement math](ARCHITECTURE.md)
- [Relational design and ER diagram](DATABASE_SCHEMA.md)
- [API guide](API_DOCUMENTATION.md)
- [Developer guide and production migration](DEVELOPMENT_GUIDE.md)
- [Testing guide](TESTING_GUIDE.md)
- [Project status and AI contribution](PROJECT_STATUS.md)
- [Interview study guide](INTERVIEW_GUIDE.md)

The coastal illustration was generated for this project. Icons come from Lucide and the self-hosted DM Sans and Fraunces fonts come from Fontsource. Their package licenses are included in the installed dependencies.
