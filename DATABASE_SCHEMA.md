# Database schema

The SQLAlchemy definitions live in [models.py](backend/app/models.py). The initial Alembic revision is [29c21fc17bb1](backend/migrations/versions/29c21fc17bb1_initial.py). Each table has an integer primary key named id and a creation timestamp named created. Application timestamps are UTC stored without a timezone. Dates and HH:MM itinerary times are local travel labels.

```mermaid
erDiagram
    USERS ||--o{ SESSIONS : authenticates
    USERS ||--o{ MEMBERS : participates
    TRIPS ||--|{ MEMBERS : includes
    TRIPS ||--o{ INVITATIONS : grants
    USERS o|--o{ INVITATIONS : redeems
    TRIPS ||--|{ DAYS : spans
    DAYS ||--o{ ITEMS : contains
    TRIPS ||--o{ ITEMS : scopes
    MEMBERS ||--o{ ITEMS : creates
    MEMBERS ||--o{ ITEMS : edits
    TRIPS ||--o{ EXPENSES : tracks
    MEMBERS ||--o{ EXPENSES : pays
    MEMBERS ||--o{ EXPENSES : records
    EXPENSES ||--|{ SPLITS : allocates
    MEMBERS ||--o{ SPLITS : owes
    TRIPS ||--o{ SETTLEMENTS : keeps
    MEMBERS ||--o{ SETTLEMENTS : sends
    MEMBERS ||--o{ SETTLEMENTS : receives
    MEMBERS ||--o{ SETTLEMENTS : confirms
    TRIPS ||--o{ REQUEST_KEYS : scopes
    MEMBERS ||--o{ REQUEST_KEYS : submits
    TRIPS ||--o{ MESSAGES : hosts
    MEMBERS ||--o{ MESSAGES : writes
    TRIPS ||--o{ MEDIA : stores
    MEMBERS ||--o{ MEDIA : uploads
    EXPENSES o|--o| MEDIA : receipt
    TRIPS ||--o| SUMMARIES : generates
    TRIPS ||--o{ AUDIT_LOGS : preserves
    MEMBERS ||--o{ AUDIT_LOGS : acts
    AUDIT_LOGS ||--o{ NOTIFICATIONS : triggers
    USERS ||--o{ NOTIFICATIONS : receives
```

## Data dictionary

| Table | Fields besides id and created | Integrity and access paths |
|---|---|---|
| users | name, email, password_hash | Unique normalized email. Only the account owner receives their email. |
| sessions | user_id, nonce, expires | Indexed by user and expiry. Each login has a different nonce. |
| trips | name, description, destinations, start, end, currency, budget, completed, archived | End on or after start, nonnegative budget, only completed trips may be archived. |
| members | trip_id, user_id, role, read_to | Unique trip and user pair. Indexed user. Role is owner, admin or member. Read cursor survives message deletion. |
| invitations | trip_id, digest, expires, used_by | Unique token digest. Nullable redeemer. Trip index. |
| days | trip_id, date | Unique date per trip. Unique trip and ID pair for safe references. |
| items | trip_id, day_id, title, kind, location, start, end, estimate, notes, link, status, position, creator, editor, modified | Composite day reference. Ordered index on trip, day and position. |
| expenses | trip_id, title, amount, date, payer, category, description, method, creator, version, deleted | Positive minor units. Trip and date index. Unique trip and ID pair. |
| splits | trip_id, expense_id, user_id, amount, weight | Unique expense and participant. Nonnegative amount and input weight. Composite reference to expense. |
| settlements | trip_id, sender, recipient, amount, creator | Indexed trip, positive amount, distinct parties. Never represents an instruction to a bank. |
| request_keys | trip_id, user_id, key, digest, result | Unique trip, user and UUID. Original response retained as JSON for retries. |
| messages | trip_id, user_id, body | Indexed by trip and ID. SQLite AUTOINCREMENT protects read cursors from ID reuse. |
| media | trip_id, user_id, purpose, expense_id, filename, caption, mime | Unique generated name. Nullable unique attachment per expense. One cover enforced by the locked replacement operation. |
| summaries | trip_id, data, generated | One derived report per trip. JSON is rebuilt from SQL. |
| audit_logs | trip_id, user_id, action, target, details | Trip, action and target index. Polymorphic target is historical and can refer to deleted data. |
| notifications | user_id, audit_id, seen | Indexed recipient. Notification text resolves through the audit event. |

Financial actors, authors and participants reference the composite membership key (trip_id, user_id). An expense cannot point at another trip's payer. A split or receipt must reference the same trip as its expense. SQL foreign keys and cascade rules guard ownership. SQLite connections explicitly enable foreign keys.

Services enforce the single immutable owner, time ordering, per-day limits, allowed lifecycle transitions, locked currency, split sum and settlement direction. Creation inserts the trip, owner and date rows together. Date changes rebuild days only before completion and when there are no items. Completed trips may be corrected until archive. Restoration returns a trip to completed status. Passing the end date yields Past until someone explicitly completes the trip.

Financial snapshots in audit_logs, retry responses in request_keys and the regenerated summaries are deliberate derived copies. Application calculations always read current active expenses, splits and recorded settlements. A correction does not rewrite old audit events.
