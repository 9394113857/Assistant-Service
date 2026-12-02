

> **Shared architecture map:** [Open the common interactive 3D diagram](./06_COMMON_3D_ARCHITECTURE_DIAGRAM.html) · [Read the flow and service explanations](./06_COMMON_3D_ARCHITECTURE_DIAGRAM.md)
# 🗂️ Repository Tree & File Purpose Guide

This guide explains the common project layout and the service-specific folders. It is a learning map, not a promise that every repository contains every file. Always compare with the actual branch tree.

## Common root layout

```text
repository/
├── app/                         # Flask application package
│   ├── __init__.py              # Application factory / blueprint registration
│   ├── config.py                # Environment-based configuration
│   ├── extensions.py            # Shared Flask extensions (DB, migrations, etc.)
│   ├── api/ or routes/           # REST API route/blueprint modules
│   ├── models/                  # SQLAlchemy ORM table models
│   └── services/                # Business logic / orchestration
├── tests/                       # Pytest unit, integration and regression tests
├── migrations/                 # Alembic migration environment and history
│   ├── env.py
│   ├── alembic.ini
│   ├── script.py.mako
│   └── versions/                # Versioned schema-change scripts
├── .github/workflows/           # CI, Docker release, CD and manual DB workflows
├── docs/                        # Human-readable project and operations guides
├── requirements.txt             # Runtime Python dependencies
├── requirements-dev.txt         # Development/test dependencies where present
├── pytest.ini                   # Pytest discovery/configuration
├── Dockerfile                   # Instructions to build the service image
├── run.py / wsgi.py              # WSGI application entry point(s)
└── .gitignore / .dockerignore   # Files excluded from Git / Docker build context
```

## What each major area is for

| File/folder | Responsibility | Usually changed when |
|---|---|---|
| `app/__init__.py` | Builds Flask app, loads config, initializes extensions and registers routes | App setup/blueprint registration changes |
| `app/config.py` | Development/test/production configuration | New configuration setting |
| `app/extensions.py` | Shared extension instances, e.g. SQLAlchemy and migration extension | Extension wiring changes |
| `app/api/` or `app/routes/` | HTTP endpoints and request/response handling | REST API changes |
| `app/services/` | Business rules and orchestration | Business behaviour changes |
| `app/models/` | ORM entities mapped to DB tables | Data model/schema changes |
| `tests/` | Automated behavioural checks | Every feature/bug fix |
| `migrations/versions/` | Ordered schema history | A database schema change |
| `.github/workflows/` | Automation definitions | CI/CD/inspection workflow changes |
| `Dockerfile` | Image build and runtime command | Runtime packaging changes |
| `requirements*.txt` | Python dependency pins | Add/update dependency |
| `docs/` | Operational notes, architecture and learning guides | Process/architecture changes |

## Service-specific code map

### 🔐 Auth Service
- `app/api/auth_routes.py`: auth REST endpoints.
- `app/services/auth_service.py`: authentication/business service logic.
- `app/models/user.py`, `token_blacklist.py`: persisted user/token data.
- `tests/unit/` and `tests/integration/`: model/role and route tests.
- `migrations/versions/`: auth schema revisions.

### 🛍️ Product Service
- `app/api/product_routes.py`: product API.
- `app/services/product_service.py`: product business logic.
- `app/models/product.py`: product persistence model(s).
- `tests/unit/`, `tests/integration/`: product model, stock idempotency and route tests.
- `migrations/versions/`: product/variant/stock schema revisions.

### 🛒 Cart/Order Service
- `app/api/cart_routes.py`, `checkout_routes.py`, `orders_routes.py`: cart, checkout and order APIs.
- `app/services/`: cart, checkout, order, invoice, event and analytics workflows.
- `app/models/`: cart item, order, order item, order event, invoice history and analytics.
- `tests/`: cart mutations, checkout, retry safety, cancellation idempotency and route integration.
- `migrations/versions/`: checkout request, order events, invoice/analytics and initial schema revisions.

### 🤖 Assistant-Service
- `app/routes/assistant_routes.py`: assistant API route.
- `app/intents/`: intent-specific handlers.
- `app/services/`: orchestration, intent registry/service, ML loader and tool routing.
- `app/models/`: chat sessions/messages and training review logs (SQLAlchemy models).
- top-level `models/assistant_intent_model.pkl`: trained ML artifact, not a database model.
- `tests/`: chat, intent, ML loading, product filtering, order lifecycle and training-review tests.
- `migrations/versions/`: assistant tables, guest sessions and training-review audit revisions.

## How to decide where a change belongs

- New endpoint or HTTP validation → route/blueprint.
- Reusable business rule or multi-step flow → service layer.
- New persisted entity/column/relationship → ORM model plus a reviewed migration.
- Bug fix → implementation plus a regression test.
- Automated build/deploy/inspection behaviour → workflow YAML.
- Dependency/runtime change → requirements, Dockerfile, configuration and tests as needed.
- Explanation/runbook → docs.

Keep changes within the owning microservice. Avoid importing another service's internal Python modules; communicate through its REST API/contract instead.
