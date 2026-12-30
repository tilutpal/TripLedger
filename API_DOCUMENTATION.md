# API guide

Start with [Swagger UI](http://127.0.0.1:8000/docs), [ReDoc](http://127.0.0.1:8000/redoc) or the [OpenAPI JSON](http://127.0.0.1:8000/openapi.json). Route paths below start at `/api`. All browser requests use the same origin through Vite or nginx. Sign in through Swagger before trying private operations. Cookies are set by the server.

| Method | Path | Operation |
|---|---|---|
| GET | /health | Check the migrated SQL database and Redis when enabled |
| POST | /auth/register | Supply name, email and 10–128 character password |
| POST | /auth/login | Supply email and password |
| POST | /auth/refresh, /auth/logout | Rotate the token pair or revoke the session |
| GET, PUT | /auth/me | Read your account or update your name |
| POST | /auth/verification | Request a verification code while signed in. Returns 202. |
| POST | /auth/verify | Confirm the signed-in account with code. |
| POST | /auth/forgot | Supply email. Returns 202 for both known and unknown valid addresses. |
| POST | /auth/reset | Supply code and new_password. Verifies the address and ends all sessions. |
| POST | /auth/password | Supply current_password and new_password. Creates a fresh session and revokes the others. |
| POST | /auth/close | Supply current_password. Transfer ownership of shared trips first. |
| GET, POST | /trips | List your trips in pages of 20 or create a trip |
| POST | /join | Redeem a code using a JSON token field |
| GET, POST | /notifications, /notifications/read | Read the latest 20 notifications or mark yours seen |

The account response includes verified, verification_required and local_mail. In public mode, trip operations require email confirmation and interactive API documentation is disabled. Codes for verification and password reset are single-use, expire after 20 minutes and are replaced on resend. See [mail delivery](RELEASE_GUIDE.md#local-email-preview) for local use. A 202 response acknowledges a request without confirming delivery.

## Trip routes

Append each suffix to `/api/trips/{tid}`. Every operation checks membership. Replace brace placeholders with IDs. Paging uses a nonnegative offset unless noted.

| Method | Suffix | Behavior |
|---|---|---|
| GET, PUT | (none) | View trip details including role, days, members, ledger and recent events. Managers may update trip metadata. |
| POST | /invites | Without a body, return a one-time token. With an email field, queue the code for that address and return queued. The recipient must verify that address to join. |
| PUT | /members/{uid}/{role} | Owner can assign admin or member. |
| DELETE | /members/{uid} | Leave as a non-owner, remove a non-owner as owner, or remove a member as admin. |
| POST | /owner/{uid} | Current owner transfers the trip to an active traveler and becomes admin. |
| POST | /state/{state} | Complete, archive or restore using lowercase verbs. |
| GET, POST | /items | Read a day using ?day_id= or add an entry. Maximum 100 per day. |
| PUT, DELETE | /items/{iid} | Replace or remove an activity. |
| POST | /items/{iid}/move/{direction} | Swap neighbors using up or down. |
| GET, POST | /expenses | List 25 active bills including shares, or create one. |
| PUT, DELETE | /expenses/{eid} | Replace with the current version in the body, or void using ?version=. |
| GET | /expenses/{eid}/history | Audit snapshots, newest first, 25 per page. |
| GET, POST | /settlements | List 25 recordings or record an amount already settled. |
| GET, POST | /messages | Read the last 40 in chronological order or post a body string. Pass ?before= with the oldest ID to load history. |
| POST | /messages/{mid}/read | Advance the current user's read cursor. |
| DELETE | /messages/{mid} | Author or manager may delete. |
| WebSocket | /events | Send access cookie and allowed Origin. Receives refresh or ping events. |
| GET, POST | /media | List gallery uploads, 24 per page. Upload via multipart form. |
| GET, DELETE | /media/{mid} | Private streaming or deletion. Use ?thumb=true for a preview or ?download=true for an attachment. |
| GET | /summary, /report.pdf | Report JSON or PDF after completion. |

Invitations expire after 72 hours. Transfers, removals and departures invalidate outstanding codes. A removed traveler loses trip access and the socket closes with 4403 on recheck. Historical bills and recorded settlements remain. Account closure also removes the user's messages, gallery uploads and covers. Receipts, shared plans and financial records remain.

## Example request bodies

A new trip uses one fixed currency and integer minor units.

```json
{
  "name": "Hills weekend",
  "destinations": "Hillside",
  "start": "2027-03-05",
  "end": "2027-03-07",
  "budget": 150000,
  "currency": "INR"
}
```

For an activity use a day ID from the detail response.

```json
{
  "day_id": 1,
  "title": "Group walk",
  "kind": "Activity",
  "start": "08:00",
  "end": "09:30",
  "estimate": 0,
  "status": "Planned"
}
```

An expense uses actual user IDs from members. The following example assigns 60% and 40%. For exact splits supply minor units summing to amount. For equal splits supply 1 for each included member.

```json
{
  "key": "04fe63ba-c21d-4d67-bba3-546d0df103ac",
  "title": "Lunch",
  "date": "2027-03-06",
  "payer": 1,
  "amount": 50001,
  "category": "Food",
  "method": "percentage",
  "participants": {"1": 6000, "2": 4000}
}
```

The response includes shares, receipt ID, version, method and original participant weights. Reuse the same UUID and payload for retries. Use a new UUID for an edit and supply the current version. Only the expense creator or manager may edit, void or attach a receipt. Each bill, budget or activity estimate is capped at 10^12 minor units. Trip spending, estimates and recorded settlement amounts each have a 10^15 aggregate cap.

A trip detail response lists suggested matches. Only record a completed obligation. Each recording must fit both current balances.

```json
{
  "key": "19912bf1-0bd1-4430-a362-5a22231b007a",
  "sender": 2,
  "recipient": 1,
  "amount": 20000
}
```

Media form fields are file, optional caption, purpose (gallery, cover or receipt), and expense_id for a receipt. Images support JPEG, PNG and WebP up to 8 MiB and 20 megapixels. MP4 and WebM up to 40 MiB are gallery-only. Containers, codecs and image contents are checked. Original filenames are discarded.

## Client behavior

HTTP 201 denotes creation, 200 a normal response, 401 an invalid or expired session and 403 a denied operation. Inaccessible trips and missing scoped records return 404. Conflicts use 409. Size, format and validation errors use 413, 415 and 422. Body-bearing requests need Content-Length. Sensitive endpoints use 429 for throttling. Errors include detail. After 401, attempt one refresh with the cookie and retry the original request once. After a version conflict reload the entity before editing.

Connect to `ws://127.0.0.1:5173/api/trips/{tid}/events` for local updates. The socket sends no private user text. On a refresh event, read the affected view again with HTTP. Use POST for messages, authenticated DELETE for removal, and reconnect with backoff after session renewal. Use wss with HTTPS.
