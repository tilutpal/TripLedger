# Studying TripLedger for interviews

Start by running the app with two browser profiles. Make a change in one and explain which files and tables are touched before the other window updates.

## Topics in learning order

1. **Python and FastAPI.** Trace a POST from the Pydantic request model through dependency injection, validation, authorization, SQLAlchemy flush and commit. Explain the difference between sync handlers in the thread pool and the async WebSocket loop. Read app/db.py and app/chat.py.
2. **Relational design.** Draw users, trips, members, expenses and splits from memory. Explain why membership is a many-to-many join and why a composite foreign key protects trip boundaries. Practice a query grouping paid amounts by member. Use separate aggregates for shares to avoid counting a payer's bill once per participant.
3. **Money and algorithms.** Walk through allocating 101 minor units to three people. Show why the largest-remainder rule produces 34, 34 and 33 in ID order. Explain how a 50% share of one unit is rounded. Prove zero sum by adding contributions for each bill and settlement. Trace greedy matching for balances of −700, −300, +600 and +400. Explain why fewer transactions can be possible with a different matching.
4. **Transactions and concurrency.** Contrast an idempotency key with an optimistic version number. A retry can return the previous response. Two users starting from the same bill version cannot both overwrite it. Compare SQLite's single writer with PostgreSQL row locks and multi-version reads. Explain why a read-only dashboard needs one consistent snapshot.
5. **Security.** Distinguish hashing a password from signing a token. Explain Argon2id, JWT expiry, rotating refresh credentials, revocation, SameSite cookies, Origin checks, rate limits, role checks and object-level access. Explain why file extensions alone are insufficient and why the media store has no public static mount.
6. **React.** Follow a form through controlled selection state, FormData, validation, the API client and refreshed views. Study useEffect cleanup for stale requests and socket reconnects. Try editing a bill while a second window changes the same version. Inspect the resulting 409 response.
7. **WebSockets and Redis.** A message is committed to SQL before observers receive an invalidation. Missing a signal is recoverable by reloading history. Compare shared revision polling, pub/sub and a durable event log. Explain why separate API processes cannot coordinate with local dictionaries alone.
8. **Performance.** Explain the query-count test for an expense page. Consider indexes for trip history, cursor pagination and pre-aggregation. Discuss PDF generation costs, a worker crash after removing a queue item, job retries, dead-letter handling and periodic reconciliation of orphaned files.
9. **Testing and deployment.** Compare unit, API, concurrency and browser checks. Explain how Alembic evolves a schema and why generating SQL offline does not exercise PostgreSQL locking. Walk through persistent volumes, the reverse proxy, health checks, environment secrets and a rollback rehearsal.

## A small SQL exercise

Use a bound trip ID. Predict the results before running it on the demo. The LEFT JOIN preserves travelers who have no recorded payments.

```sql
SELECT m.user_id, u.name, COALESCE(SUM(e.amount), 0) AS paid_minor
FROM members AS m
JOIN users AS u ON u.id = m.user_id
LEFT JOIN expenses AS e
  ON e.trip_id = m.trip_id AND e.payer = m.user_id AND NOT e.deleted
WHERE m.trip_id = :trip_id
GROUP BY m.user_id, u.name
ORDER BY m.user_id
```

For the next exercise write a second query over splits joined to active expenses and subtract each member's share. Include incoming and outgoing recordings. Compare the answer with the UI.

## What to present

Follow the [two-user walkthrough](RELEASE_GUIDE.md#a-five-minute-portfolio-walkthrough), explain one failed test and its fix, and draw the data model. Be explicit about the role of Codex in implementing this project and identify your own experiments and decisions. Describe the SQLite and PostgreSQL tests, the backup restoration and the limits of a Redis test double. Explain why a former traveler still appears in expense history after losing trip access. Practice changing a feature, writing a regression test and explaining its trade-offs in your own words.
