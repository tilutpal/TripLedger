# Portfolio and public release

## A five-minute portfolio walkthrough

1. Run `.\.venv\Scripts\python.exe run.py` from the workspace. In a second terminal run `.\.venv\Scripts\python.exe backend\demo.py` to view the two local sample logins. Do not show credentials or verification emails when recording a demo.
2. Use separate browser profiles for Mira and Arun. Open the shared trip, add a day plan on one screen and watch the other update. Change a time to overlap an existing activity and explain the warning.
3. Add an odd-cent expense. Show the two integer shares, the recommended settlement, and the audit history after an edit. Explain why no payment moves through this app.
4. Upload a public sample image. Show the gallery and download a completed trip's PDF. For repeated live demos, create a new trip before completing it. Completion is permanent.
5. Present the [ER diagram](DATABASE_SCHEMA.md), [settlement algorithm](ARCHITECTURE.md) and [test evidence](PROJECT_STATUS.md). Explain the SQLite development path, real PostgreSQL tests and remaining deployment checks. Identify Codex's contribution and show a feature you understand well enough to change.

## Local email preview

The default configuration saves development messages under `.local/mail` with a random filename ending in `.eml`. Open the newest file in a text editor and copy just the code line. These files contain private verification material. Do not share them, place them in a public directory, or include them in an application backup. Local mode makes email confirmation optional for most actions. Joining with an email-bound invitation always requires the intended verified address.

Use Profile to request verification or change a password. From Log in, choose Forgot password to request a reset. Verification and reset codes last 20 minutes. Password changes end other sessions. Resets end all sessions, confirm control of the mail address and require another login. The server stores token digests. Closed accounts cannot sign in. Re-registering the same address creates a new identity.

## Staging checklist

Use an isolated host, private test data and separate credentials for staging. A deployment host does not need access to the local SQLite files. The production candidate can start with a fresh database. Do not migrate sample accounts into a real installation.

- Run the [GitHub Actions workflow](.github/workflows/checks.yml) after the owner authorizes a remote repository. It tests SQLite, a dedicated PostgreSQL database and Redis, builds and tests the browser app, then builds the six-service stack. The Compose smoke test checks the proxy, sessions, WebSocket updates, media worker, PDF and logout. The workflow never publishes the application.
- Rehearse the [deployment and transfer procedure](DEVELOPMENT_GUIDE.md) with the exact release commit. Use the same storage layout in staging as in the release. Validate persistence after restarting the API, worker and databases. Check that request retries do not duplicate financial entries.
- For a dedicated disposable Compose installation using the development defaults, run `docker compose up --build -d --wait`. Set `$env:DISPOSABLE_SMOKE='1'`, run `.\.venv\Scripts\python.exe backend\smoke.py` and clear that process variable with `Remove-Item Env:DISPOSABLE_SMOKE`. This test creates an account, a trip, a message and an upload. Never run it against real data.
- Use a controlled staging mailbox before enabling live mail. The backend uses authenticated SMTP with STARTTLS. Test delivery, rejected credentials, expired codes and replay. Email is sent after the HTTP response. An accepted request does not guarantee delivery. Monitor delivery failure logs. There is no persistent email retry queue.
- Confirm target devices can view the uploaded video codecs and read international names in PDFs. Check keyboard navigation, assistive technology, slow connections and simultaneous editing on the target stack. Establish load and storage limits before admitting users.

## Required settings for a public host

Put the production frontend behind an HTTPS reverse proxy or managed HTTPS ingress on the same origin as /api. Proxy WebSocket upgrades. The supplied Compose stack only publishes port 8080 on 127.0.0.1. Keep database, worker, Redis and API ports private. Set up DNS and certificates with the chosen host. Local Vite is for development.

| Setting | Purpose |
|---|---|
| PUBLIC_MODE=1 | Requires email confirmation for trip access, disables interactive API docs and validates public settings at startup |
| COOKIE_SECURE=1 | Send session cookies over HTTPS |
| COMPOSE_ORIGINS | Exact comma-separated public HTTPS origins without trailing slashes. Use APP_ORIGINS for direct API deployment. |
| JWT_SECRET | Independent high-entropy random signing key from the deployment secret manager |
| POSTGRES_PASSWORD | Independent random hexadecimal database credential for Compose |
| DATABASE_URL and REDIS_URL | Required for a standalone API and worker. Compose supplies its own service URLs. |
| MAIL_MODE=smtp | Use the authenticated SMTP transport |
| SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD, MAIL_FROM | Mail server, STARTTLS port, secret credentials and approved sender |
| FORWARDED_ALLOW_IPS | Restrict to the actual trusted proxy address or network. Test client-IP rate limits through the complete proxy chain. |

The configuration guard cannot verify DNS, certificate validity, proxy behavior or delivery. Configure the edge to strip untrusted forwarding headers and ensure nginx receives the actual client address. Restrict database runtime permissions separately from migration permissions on a managed production database. Keep secrets in the hosting provider's secret manager. The public flag does not publish a server.

## Recovery and operations

- Pause writes and thumbnail processing. Run `.\.venv\Scripts\python.exe backend\backup.py` on a machine with DATA_DIR and database credentials for the intended installation. The command creates a new private backup directory with the database, media folder and SHA-256 file manifest. Do not use a partial backup without a manifest. PostgreSQL requires compatible pg_dump and pg_restore tools on PATH or in PG_BIN. For containers use a protected backup job with database access and the correct media volume. The default backend image does not include the PostgreSQL client executables.
- Verify that the account responsible for recovery can read the snapshot. A backup created by an isolated test account can be private to that account. Compare the database and media file hashes against manifest.json before restoring.
- Schedule encrypted off-host backups of SQL and private media. Protect them as sensitive personal data. The helper does not automatically schedule backups or move them off the host. Decide retention and deletion policies before accepting real users.
- Restore into an empty test environment. For PostgreSQL, restore ledger.dump using pg_restore with --exit-on-error. For SQLite use the copied ledger.sqlite. Restore media into DATA_DIR/media and verify manifest hashes, row counts, balances, read permissions and downloads. Rotate keys and invalidate restored sessions, codes and pending invitations before switching real traffic. Never overwrite the sole good copy.
- The account migration refuses online downgrade when inactive memberships or closed accounts exist. Reverting those flags could accidentally restore access. Use an isolated pre-upgrade backup for recovery.
- Monitor /api/health, response latency and errors. Requests reaching the API handler include X-Request-ID and Server-Timing. Responses over 1.5 seconds or at least 500 are logged with route templates. Configure external uptime checks and alerts. Watch Redis queue depth, memory, disk, SMTP failures and failed previews.
- The thumbnail worker uses the tripledger:thumbnails Redis stream with the preview-workers consumer group. It reclaims abandoned jobs after 60 seconds. Three processing failures move a job to tripledger:failed. Inspect those entries and resolve the cause before requeueing. The worker heartbeat expires after 90 seconds. The previous list-based worker must finish old jobs before a version upgrade. A failure before enqueue can still require rebuilding missing previews.
- Keep the previous application image and data snapshot available. If a release fails, pause traffic, confirm schema compatibility and restore the previous version in isolation. Reconcile new writes before switching back.

## Decisions reserved for the project owner

Choose the deployment provider, budget, public domain, outgoing mailbox, data region, backup retention and support contact before launch. Approve any remote push, public deployment or paid service separately. Review the data handling description and create a privacy notice appropriate to the actual deployment before accepting real users. No external account, public host, paid service or scheduled automation was created.
