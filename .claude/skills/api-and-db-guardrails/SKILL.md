---
name: api-and-db-guardrails
description: Safety rules for HTTP APIs and databases. Use when adding or changing an endpoint, request or response schema, SQL query, ORM model or migration.
---

# API and database guardrails

## API

- Validate every input at the boundary with an explicit schema. Reject unknown fields.
- Check authentication **and** ownership of the specific record, not only that a user is logged in.
- Return stable error shapes. Never return stack traces or SQL.
- Paginate every list endpoint with a maximum page size.
- Make retried writes idempotent.
- Additive changes only. Removing or renaming a field needs a new version.

## Database

- Parameterised queries only.
- One migration per change. Never edit a migration that has been applied.
- Use expand, migrate, contract: add the new column, backfill in batches, switch reads, drop later.
- Index new foreign keys and new filter columns. On large tables create indexes without locking writes.
- `UPDATE` and `DELETE` need a `WHERE`; check the row count with a `SELECT` first.
- Keep transactions short, with no network calls inside.

## Stop and ask

- Any command against a non-local database.
- Dropping or truncating anything.
- A migration that rewrites a large table.

## Done when

- A test covers the success case, invalid input and another user's record.
- The migration was applied to a disposable database, and rolled back if rollback is supported.
