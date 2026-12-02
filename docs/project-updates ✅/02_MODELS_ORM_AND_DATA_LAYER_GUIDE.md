

> **Shared architecture map:** [Open the common interactive 3D diagram](./06_COMMON_3D_ARCHITECTURE_DIAGRAM.html) · [Read the flow and service explanations](./06_COMMON_3D_ARCHITECTURE_DIAGRAM.md)
# 🧩 Models, ORM & Data Layer Guide

## What is a model?

A model is a Python class representing a database entity/table and its columns, relationships, constraints, and behaviour. In our Flask services, the database layer uses **Flask-SQLAlchemy**, built on **SQLAlchemy ORM**, with PostgreSQL as the production relational database (and a test database/configuration for automated tests).

This is not simply a collection of raw SQL strings. The ORM maps Python objects to relational rows, while still allowing explicit SQL when a carefully controlled query is the better tool.

## Why use an ORM?

- Maps Python classes and objects to database tables and rows.
- Expresses relationships and constraints in one place.
- Supports transactions and parameterized queries.
- Helps keep route handlers separate from persistence logic.
- Integrates with Alembic/Flask-Migrate to compare model metadata and create schema migration scripts.

The ORM does **not** remove the need to understand SQL, indexes, foreign keys, transaction isolation, query plans, or database constraints.

## How the layers fit together

```text
HTTP request
    ↓
Flask route / REST API
    ↓
Service or business-logic layer
    ↓
SQLAlchemy ORM model + session
    ↓
PostgreSQL tables / indexes / constraints
```

Routes should validate HTTP input and produce HTTP responses. Services coordinate business rules. Models describe persisted data. Keep business rules out of route functions where a service/model layer is more appropriate.

## Model folders in these repositories

- **Auth:** `app/models/user.py`, `app/models/token_blacklist.py` and `app/models/__init__.py`.
- **Product:** `app/models/product.py` (and related model definitions as the schema evolves).
- **Cart/Order:** `app/models/cart_item.py`, `order.py`, `order_item.py`, `order_event.py`, `invoice_history.py`, `order_analytics.py`.
- **Assistant:** `app/models/chat_session.py`, `chat_message.py`, `assistant_training_log.py`.

The exact model inventory is whatever exists on the branch being reviewed. Check imports/registration in the Flask app factory and `app/extensions.py`.

## A model class is not the same thing as an ML model

In Assistant-Service there is also a top-level `models/` directory containing `assistant_intent_model.pkl`. That is a serialized machine-learning estimator/artifact used by the intent prediction code. It is **not** a SQLAlchemy table model. The SQLAlchemy database models live under `app/models/`.

## Good model design practices

- Use explicit primary keys, foreign keys, unique constraints, and indexes where justified.
- Store money in an appropriate exact numeric/decimal representation, not binary floating point.
- Define relationships intentionally and avoid accidental N+1 queries.
- Keep ownership checks in the service/API path; never trust a client-supplied user ID alone.
- Use transactions for multi-row business operations.
- Make stock, checkout, cancellation, and retry operations safe against duplicate execution.
- Avoid putting secrets or database credentials in model files.

## Adding or changing a model

A model change alone does not alter an existing PostgreSQL table. The normal schema-change process is:
1. Update the SQLAlchemy model.
2. Generate an Alembic migration from model metadata.
3. Review the generated Python migration carefully.
4. Apply it to the intended database with the controlled migration workflow.
5. Verify the revision and resulting schema.

See `03_ALEMBIC_MIGRATIONS_AND_POSTGRESQL_GUIDE.md` for revision/head terminology and the safe workflow.
