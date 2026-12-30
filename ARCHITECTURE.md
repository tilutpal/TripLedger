# Architecture

TripLedger uses one deployable API and one SQL transaction boundary per request. This keeps a traveler's role, share allocation, history and completed report consistent without distributed transactions.

```mermaid
flowchart LR
 Browser[React client] -->|HTTP and WebSocket| Proxy[Vite or nginx]
 Proxy --> API[FastAPI]
 API -->|SQLAlchemy| DB[(SQLite or PostgreSQL)]
 API --> Storage[Private media store]
 API --> Local[Process state and background tasks]
 API --> Mail[Local mail previews or authenticated SMTP]
 API --> Redis[(Optional Redis)]
 Redis --> Worker[Thumbnail worker]
 Worker --> Storage
 Migrations[Alembic] --> DB
```

## Module map

| Area | Responsibility |
|---|---|
| backend/app/config.py, db.py, models.py | Runtime configuration, sessions, read consistency, locking, membership and integrity |
| auth.py, mail.py, main.py | Credentials, JWT cookies, email verification, recovery, request policies, CORS and errors |
| planning.py, membership.py, activity.py | Trip lifecycle, invitations, ownership, departures, account closure, days, events, notifications and report refresh |
| ledger.py | Validation, deterministic allocation, version checks, snapshots, summaries and settlement matching |
| chat.py, runtime.py | Chat history, read markers, authorized refresh signals, cache and throttling |
| media.py, storage.py, worker.py | Access controls, sanitization, file lifecycle, thumbnails and Redis jobs |
| reports.py | Materialized summaries and PDF rendering |
| frontend/src/main.jsx, Account.jsx, ui.jsx, api.js | Routing, account and dashboard views, reusable controls, request/session handling and reconnection |
| TripForm.jsx, Trip.jsx, Ledger.jsx, Shared.jsx | Trip creation, overview, planner, ledger, conversation, gallery and final report |

## Trust boundaries

A random session nonce is included in two signed HS256 JWTs. The access cookie lasts 15 minutes and the refresh cookie is scoped to /api/auth and expires after 14 days. Both are HTTP-only and SameSite Strict. Refresh rotates the nonce, revoking the previous pair. Logout deletes the session. Each request checks the session and object membership. A trip owner may grant or revoke admin status. A member can modify their own bills and uploads, edit the shared plan, and attest to a settlement involving them. Admins and owners can moderate, manage settings, issue codes and complete trips. Invitations store SHA-256 digests of random single-use codes and expire after 72 hours.

Verification and recovery use separate expiring codes. Only digests are stored in SQL. Resending replaces the previous code of that kind. Changing a password creates a fresh session. A reset or account closure revokes all sessions and outstanding account codes. The local preview files contain usable codes and must stay private. Public mode requires verified accounts for trip access and checks its settings at startup. See [release configuration](RELEASE_GUIDE.md#required-settings-for-a-public-host).

Access requires an active membership. A transfer makes the previous owner an administrator. Transfer and departure revoke unused invitations. Former travelers remain in historical allocations, and a fresh invitation can restore membership. Closing an account disables login, replaces profile identifiers, removes messages and personal gallery or cover uploads, and preserves receipts, shared plans, audit entries and ledger records. Shared text may still contain identifying information. Owners must transfer shared trips before closing.

Writes check browser Origin and Fetch Metadata. CORS has an explicit allowlist. Keep one trusted origin behind HTTPS for a deployed site and enable Secure cookies. React renders user text and only validated HTTP(S) URLs become itinerary links. Sensitive input is omitted from validation errors. No access or refresh token is written to browser storage. Auth throttles are fixed windows per client address. A reverse proxy must strip untrusted forwarded headers before enabling trusted proxy support.

## Financial invariants

All amounts are integers. INR 10.05 becomes 1005. JPY has zero fractional digits, KWD has three, and other supported currencies have two. A percentage of 12.34 is 1234 basis points. The browser splits decimal strings into digits and uses BigInt for exact input checks before passing safe integer JSON values. No currency conversion occurs.

For an equal split use unit weights. For percentages require nonnegative weights summing to 10,000. Compute each floor share and its remainder with `divmod(total * weight, sum(weights))`. Distribute remaining units in descending order of remainder, breaking ties by ascending user ID. Exact shares must already sum to the total. Splitting 101 between two equal participants assigns 51 to the smaller ID and 50 to the other. Zero shares can occur on very small bills. The payer can be outside the participant subset.

Each bill and its split rows are written together. A unique (trip, author, request UUID) and payload digest replay a successful submission or reject a changed payload. An integer version prevents stale updates. Edits replace splits and append a full revision snapshot. Deletions retain the expense and history with a tombstone. SQLite uses BEGIN IMMEDIATE for writers. PostgreSQL uses SELECT FOR UPDATE on the trip. Multi-query reads use an explicit SQLite transaction or a PostgreSQL repeatable-read snapshot. No balance is taken from a cache.

For each member compute

```text
net = paid - allocated share + recorded outgoing - recorded incoming
```

Each expense adds as much to paid as to shares. Each settlement has equal and opposite effects. The sum of all nets must therefore be zero. A negative net owes money. Sort debtors and creditors by descending absolute balance with an ID tie-breaker. Match the current pair for the smaller outstanding amount. Advance every side that reaches zero. Each step clears at least one balance and the last step clears two. For k nonzero members this uses at most k − 1 suggestions. The greedy rule has no guarantee of a globally minimal count. Bill allocation costs O(p log p) for p participants. Computing balances scans E bills, S shares and R recordings, then sorts M members in O(M log M). Matching takes O(M) additional space and time. An empty or balanced ledger returns no transfers.

Recorded amounts are checked against both outstanding balances under the writer lock. A new request UUID represents a distinct action. Editing or voiding an old bill can create a reverse obligation after a previous settlement. The historical recording remains. The PDF's per-person average rounds half up for display and never changes any share.

## Live updates, reports and storage

The client posts validated mutations via HTTP. After SQL commit a fresh opaque trip revision is stored with a one-day TTL. WebSockets poll the process-local or shared Redis value every 350 ms and send invalidations. Each new socket, changed revision and heartbeat rechecks membership and session. Clients fetch authorized state and reconnect with backoff. This coalesces rapid changes without putting messages, balances or media into events. The local fallback is single-process. Dashboard and notification refresh intervals are separate.

Completion builds a summary from current SQL data. Relevant changes rebuild that row in the same transaction. The report distinguishes planned destinations from completed locations, uses the latest four gallery uploads, and keeps receipts and covers out of the gallery. The PDF cache is keyed by trip and report generation timestamp, checked after authorization and expired after two minutes.

File paths use random keys and a private root. Uploads are bounded at the request and file levels. Still images are decoded, oriented and re-encoded as JPEG without source metadata. Video uploads are remuxed with allowed codecs, without copying container tags, and decoded for a first-frame check. No GPS fields are extracted. Creation registers rollback cleanup and deletions run after commit. SQL and disk lack a shared atomic commit, so crashes can leave files requiring reconciliation. To use an object store, replace LocalStore and the file response with authenticated streaming, and provide temporary file access to the worker and PDF renderer. Keep storage keys private.

FastAPI creates thumbnails after the response locally. With Redis, a separate worker reads a stream using a consumer group, reclaims pending entries idle for 60 seconds and acknowledges each job after processing or scheduling the next attempt. The third failure moves the job to a separate stream for review. Jobs can be delivered more than once. A crash between committing the upload and submitting the job may leave a missing preview. See [recovery and operations](RELEASE_GUIDE.md#recovery-and-operations).
