# Stage 3 — Conversation History

## Ownership model

- Authenticated customer conversations are scoped to the verified Auth-Service JWT identity (user_id). The history API also checks the Auth Service profile and permits the customer role "user" only.
- Guest history uses a separate 256-bit random bearer credential. The browser sends it in the X-Guest-Conversation-Token header; only its SHA-256 hash is stored in guest_conversation_owners.
- Guest credentials are kept in sessionStorage, so they survive a same-tab refresh but are isolated to that browser tab. They expire after 30 days.
- A conversation UUID identifies a conversation; it is never treated as an authentication credential.
- Existing guest sessions without guest_owner_id remain unchanged and are excluded from guest history. They cannot be claimed by presenting their UUID. Starting secure guest history creates a new conversation.
- Authenticated legacy sessions that have no conversation UUID receive a new UUID in the Stage 3 migration. Their existing user_id remains the ownership boundary.

## History API

All routes are under /api/v1/assistant.

| Method | Route | Purpose |
|---|---|---|
| POST | /guest-owner | Issue a guest history credential |
| GET | /conversations | List the caller's conversations (limit 1–50, opaque cursor) |
| GET | /conversations/{id}/messages | Read chronological messages (limit up to 100, opaque cursor) |
| PATCH | /conversations/{id} | Rename (title 1–120 characters) |
| POST | /conversations/{id}/archive | Archive |
| POST | /conversations/{id}/restore | Restore an archived conversation |
| DELETE | /conversations/{id} | Soft-delete |

Ownership failures return the same 404 response for unknown and other-owner conversation IDs. Deleted conversations are excluded from normal history and message retrieval. Delete is a soft delete; it does not physically purge messages.

## Migration and runtime behavior

1. Update SQLAlchemy models and create a reviewed Alembic revision in the same feature branch.
2. CI upgrades an isolated PostgreSQL 17 database from the previous production revision to head, seeds representative legacy guest/authenticated rows, and verifies the migration backfill.
3. CI runs the full unit suite and PostgreSQL worker/concurrency integration tests.
4. The Docker startup command runs flask db upgrade before Gunicorn. PostgreSQL advisory transaction locking serializes migrations if old and new Render containers overlap. The migration process skips the background training worker; the web process starts it after the schema is current.
5. Alembic revisions are not generated automatically at runtime. Runtime code applies committed, reviewed revisions. This keeps data transformations and destructive operations under code review.

## Release sequence

Merge and release Assistant-Service first so the history API and database revision are available. Then merge and release Angular-Ecommerce. Do not deploy the frontend against an unreleased backend API.
