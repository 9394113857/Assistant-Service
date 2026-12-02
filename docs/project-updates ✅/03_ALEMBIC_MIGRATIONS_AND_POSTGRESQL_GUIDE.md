

> **Shared architecture map:** [Open the common interactive 3D diagram](./06_COMMON_3D_ARCHITECTURE_DIAGRAM.html) · [Read the flow and service explanations](./06_COMMON_3D_ARCHITECTURE_DIAGRAM.md)
# 🗄️ Alembic Migrations & PostgreSQL Operations Guide

## What is a database migration?

A migration is a version-controlled Python script describing a database schema change, such as creating a table, adding a column, adding an index, or changing a constraint. It lets each environment move from one known schema revision to another in a repeatable, reviewable way.

We use **Flask-Migrate** (Flask integration) and **Alembic** (migration engine), connected to SQLAlchemy model metadata. PostgreSQL stores the actual application data and an Alembic version table records which revision has been applied.

## What the migration files do

| Path/file | Purpose |
|---|---|
| `migrations/env.py` | Loads the Flask app's migration extension, DB engine and SQLAlchemy metadata; configures online/offline migration execution |
| `migrations/alembic.ini` | Alembic configuration |
| `migrations/script.py.mako` | Template used when generating new revision scripts |
| `migrations/README` | Migration directory notes |
| `migrations/versions/*.py` | Individual schema-change revisions; each has revision identifiers, parent/down-revision and upgrade/downgrade functions |

Do not edit old migration history casually. A migration already applied in a shared/production database is part of the historical record. Prefer a new forward migration for a correction.

## Revision, head and heads

- **Revision:** unique identifier for one migration script.
- **down_revision:** parent revision(s) this migration follows.
- **head:** latest revision at the tip of a single migration history branch.
- **heads:** all current tips when the migration graph has multiple independent branches.
- **Database current revision:** revision recorded as applied in that particular database.
- **Behind:** database current revision is an ancestor of a newer repository revision; pending migrations remain.
- **Ahead/diverged:** database revision and repository migration graph do not line up as expected; stop and inspect before applying anything.

With a linear history, there is normally one head. Multiple heads can occur after parallel feature branches independently generate migrations. Do not guess which head to upgrade. Inspect the graph and create a reviewed merge revision when appropriate.

Useful commands (run with the correct Flask app and database configuration):
```bash
flask db current
flask db heads
flask db history
flask db show <revision>
flask db check
flask db migrate -m "describe schema change"
flask db upgrade
```
`flask db migrate` generates a candidate script; it does **not** apply it. `flask db upgrade` applies pending revisions to the database. `flask db downgrade` reverses a revision only when its downgrade logic is safe and the operation has been deliberately reviewed.

## Safe migration lifecycle

```text
Inspect PostgreSQL (read-only) + backup/check target
                    ↓
Run migration status: current / heads / history
                    ↓
Change SQLAlchemy model(s)
                    ↓
Generate candidate: flask db migrate
                    ↓
Review migration Python: upgrade() and downgrade()
                    ↓
Check data/backfill/locking/nullable/default implications
                    ↓
Commit migration in feature branch and open PR
                    ↓
CI tests pass → human review → merge
                    ↓
Explicitly run controlled upgrade on the intended DB
                    ↓
Check current revision + inspect schema/data again
```

### Why review generated migrations?

Autogeneration compares metadata; it cannot reliably infer every rename, data conversion, business invariant, or safe deployment sequence. A column rename may be generated as drop+add and could lose data. Review SQL effects, table size, locks, defaults, nullability, indexes, foreign keys, backfills, and downgrade behaviour.

## Our PostgreSQL GitHub workflows

The backend repositories contain manual PostgreSQL read-only inspection workflows and database/migration management workflows. Assistant-Service also has dedicated manual Alembic overview and migration workflows. Workflow filenames and available inputs can differ by repository—open that repository's **Actions** tab and inspect its workflow YAML before running it.

Typical safe usage:
1. Run read-only inspection for tables, columns, row counts, constraints, and migration version.
2. Run migration **status/overview** to compare database current revision with repository heads/history.
3. Generate a migration only after a deliberate model/schema change.
4. Review the generated revision and PR.
5. Back up/confirm target DB and explicitly apply the upgrade.
6. Re-run status and read-only inspection to verify.

The read-only query workflow is for inspection, not migration. It enforces a single allow-listed statement, a read-only transaction, timeouts and an output cap in the current workflow implementation. Use trusted SQL and preferably a least-privilege read-only database credential.

**Critical:** a workflow commit, PR merge, release tag, or Docker deployment does not automatically mean a database migration was applied. Database schema changes require the separate, explicit migration operation configured for that repository. Never run `upgrade` against an uncertain database URL.
