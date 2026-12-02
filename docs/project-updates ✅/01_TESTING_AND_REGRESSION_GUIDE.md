

> **Shared architecture map:** [Open the common interactive 3D diagram](./06_COMMON_3D_ARCHITECTURE_DIAGRAM.html) · [Read the flow and service explanations](./06_COMMON_3D_ARCHITECTURE_DIAGRAM.md)
# 🧪 Testing & Regression Testing Guide

## Why this repository has a `tests/` folder

Tests are executable checks of service behaviour. They help us detect defects before a change reaches `main`, a release tag, Docker Hub, or Render. A passing test suite is evidence for the cases covered; it is not a guarantee that every possible production scenario is correct.

### Main test categories

| Type | What it checks | Example in our services | When to add it |
|---|---|---|---|
| Unit test | One small function/class in isolation | Model validation, intent mapping, role claim helper, stock calculation | Whenever a unit of logic is added or changed |
| Integration test | Multiple app components working together | Flask route + service + database; checkout route + order creation | For API flows, persistence, auth, and service interactions |
| Regression test | A previously broken behaviour stays fixed | A cancelled order must not restore stock twice | After fixing a bug or preventing a known incident from returning |
| Contract/API test | Request and response shape, status codes, auth requirements | Login response, product detail payload, cart endpoint response | When API contracts change or another service depends on them |
| Safety/idempotency test | Repeated or invalid requests do not cause duplicate side effects | Checkout retry, duplicate cancellation, duplicate stock ledger operation | For payments, orders, stock, retries, cancellation, and webhooks |

## What is regression testing?

A regression is an old feature that breaks because of a new code change. Regression testing means writing or running a test that protects an already-fixed behaviour.

**Example:** We discover that cancelling order #2032 restores its variant stock. A repeated cancellation must not restore stock a second time. We first reproduce the defect, fix the implementation, then add a test that performs the cancellation twice and asserts that the stock restoration happens only once. That test becomes a permanent guard.

Regression tests are especially useful when:
- a production bug was reported;
- a refactor changes shared code;
- an API response or database model changes;
- a retry, duplicate request, or race condition is possible;
- a bug crossed service boundaries (auth → cart → product → assistant).

## Test layout and current examples

The repository's `pytest.ini` sets `testpaths = tests`, discovers `test_*.py`, adds the repository root to Python's import path, and enables verbose output. `tests/conftest.py` contains shared pytest fixtures/configuration where present.

Current test examples in this repository:
- **Auth Service:** `tests/integration/test_auth_routes.py`, `tests/unit/test_models.py`, `tests/unit/test_role_claims.py`, `tests/test_profile_display_name.py`.
- **Product Service:** `tests/integration/test_product_routes.py`, `tests/unit/test_product_model.py`, `tests/unit/test_stock_idempotency.py`.
- **Cart/Order Service:** `tests/integration/test_cart_routes.py`, `tests/integration/test_checkout.py`, `tests/test_cart_item_mutations.py`, `tests/test_checkout_retry_safety.py`, `tests/test_order_cancellation_idempotency.py`.
- **Assistant Service:** chat identity/welcome, cart handler, intent registry/service, ML model loader, order lifecycle, product filtering, and training-review route tests under `tests/`.

Treat this list as a snapshot: the actual branch may add or rename tests. Read the files before assuming coverage.

## How we run tests

Local:
```bash
python -m pip install -r requirements.txt
python -m pip install -r requirements-dev.txt  # where this file exists
python -m pytest -v
```

CI runs the repository's test suite on pushes and pull requests. A failed test should be investigated; do not skip, delete, or weaken a test merely to get a green check.

## How to add a useful regression test

1. Reproduce the bug with the smallest reliable input.
2. Write an assertion that fails before the fix.
3. Implement the smallest safe fix.
4. Run the new test and the full suite.
5. Include the test and fix in the same feature branch/PR.
6. Explain the original failure and expected behaviour in the PR.

Good tests assert observable outcomes: HTTP status/body, persisted rows, quantities, stock values, ownership, or emitted events—not private implementation details unless necessary.

## Important test safety

Use isolated test databases/fixtures and test credentials. Do not point destructive tests at production PostgreSQL. Tests must not send real marketing email, charge money, create real courier shipments, or mutate live customer orders. Use mocks or test providers for external systems.
