

> **Shared architecture map:** [Open the common interactive 3D diagram](./06_COMMON_3D_ARCHITECTURE_DIAGRAM.html) · [Read the flow and service explanations](./06_COMMON_3D_ARCHITECTURE_DIAGRAM.md)
# 🚀 CI/CD, Docker & Microservice Runtime Guide

## Our service architecture

Each repository builds an independently deployable Flask REST API/microservice. The services have their own application code, configuration, tests, database connection, Docker image, CI/CD workflow, and Render web service. They communicate through HTTP APIs rather than being one large Flask application.

- **Auth Service:** identity, login/JWT and user/role-related endpoints.
- **Product Service:** product catalogue, variants and stock-related product operations.
- **Cart/Order Service:** cart, checkout and order lifecycle operations.
- **Assistant-Service:** chatbot API, intent routing, orchestration and integrations with the other services.

A microservice is an independently owned/deployed service boundary. A Docker image is the packaged filesystem, application code and runtime dependencies. A **container** is a running instance created from that image. The image is not itself the running container.

## Flask application factory and REST API

The Flask application factory (in `app/__init__.py`) creates/configures the application, loads configuration, initializes extensions and registers routes/blueprints. The root `run.py` or `wsgi.py` exposes the application entry point used by the local runner or Gunicorn.

The factory pattern lets tests create an app with test configuration and production create an app with production configuration. It also avoids initializing global app state too early. REST endpoints expose resources/actions using HTTP methods, status codes, JSON request/response contracts and authentication/authorization checks.

## Why Gunicorn?

Gunicorn is the production WSGI server that hosts the Flask application. Flask's development server is for local development, not the production process. The Dockerfile installs dependencies, copies the service into the image, and starts Gunicorn bound to the platform-provided port.

## CI: continuous integration

CI runs automatically for branch pushes and pull requests (and on the configured tag/manual events). It validates a proposed change before it can be merged or released.

Typical job steps and why they exist:
1. **Checkout:** obtain the exact commit being tested.
2. **Set up Python:** use the supported Python runtime (currently Python 3.11 in these workflows).
3. **Install dependencies:** install the service's pinned requirements and test runner.
4. **Run pytest:** execute unit/integration/regression tests; a failure makes the test job fail.
5. **Report/email:** send success/failure notification when configured.
6. **Docker build/push on eligible release tags:** build the deployable image, attach version/commit metadata where configured, authenticate to Docker Hub, push the immutable version tag, and update the configured moving tag such as `:latest`.

A green PR check means the configured CI checks passed for that PR commit. It does not mean the code is already in production.

## Branch → merge → release → deploy

```text
feature branch push ──→ CI tests
          │
          └─ pull request ─→ PR CI checks ─→ review/merge to main
                                             │
                                             ↓
                                      create vX.Y.Z tag
                                             │
                                             ↓
                                  tag CI + Docker build/push
                                             │
                                             ↓
                                   release gate in CD
                                             │
                                             ↓
                                 Render deploy hook accepted
                                             │
                                             ↓
                           startup wait → health/build-commit check
```

Why release tags? A version tag names a specific source commit and gives us a traceable release marker. The Docker build publishes a versioned image and, in this setup, also updates `:latest`. CD verifies the successful tag CI/Docker release and then calls the configured Render deploy hook.

**Important nuance for our current Render setup:** the deploy hook triggers Render to redeploy the image reference already configured on the Render service (currently the service's Docker Hub `:latest` reference). The hook does not itself choose a version tag. The immutable version tag remains useful for release traceability, while the configured moving image reference is what Render pulls. Confirm the service's configured image reference before assuming a particular tag is deployed.

CD also performs the configured startup wait and health/build-commit verification. A successful workflow trigger alone is not proof of a healthy deployment; inspect the final health and commit verification steps.

## What happens on every branch?

- Feature branch push: CI tests run; no production deploy.
- Pull request: PR CI validates the proposed merge; merge only after required checks/review.
- Merge to main: main branch CI runs; in this release strategy, a main push alone does not automatically deploy.
- Version tag push: tag CI validates and builds/pushes the Docker release; successful release conditions allow CD to run.
- Manual/scheduled CD: only use the repository's documented guarded path and confirm which successful release it selects.

Exact workflow triggers and job conditions live under `.github/workflows/`. Read the actual YAML: do not assume every repository has identical jobs or conditions.

## Why we use Docker

Docker packages the application and its dependencies into a reproducible image. This reduces differences between a developer machine and deployment environment. Docker Hub stores/publishes the image; Render pulls the configured image and starts a container from it. Environment secrets/configuration are supplied by the deployment platform, not baked into the image.

## Production verification checklist

- Check tag and source commit.
- Check tag CI test and Docker jobs both succeeded.
- Check the expected versioned image was published.
- Check CD selected the intended successful release.
- Check Render deploy completed.
- Check health endpoint and build metadata/commit.
- Inspect application logs for startup, database connectivity and model loading where relevant.
- Run a small safe API smoke test; avoid creating/cancelling real orders unless intentionally testing with test data.

 
## Database migration lifecycle (Assistant-Service)

Application startup and database schema changes are separate operations.

- The Docker container starts Gunicorn and the Flask application; it must not run `flask db upgrade` automatically.
- Use the guarded **Common Database Management** workflow for schema changes. Its migration operation is a manual, explicitly confirmed action; its status operation is read-only.
- Before deploying application code that depends on a new schema, inspect the pending Alembic revisions and validate the migration through CI, then run the guarded migration workflow and verify the resulting database revision.
- Deploy the application only after the required schema is confirmed present. For backward-compatible changes, use an expand/deploy/contract sequence where appropriate.
- A successful container startup or root health response is not proof that the database is connected or at the expected Alembic revision. Verify database readiness separately.

This separation prevents a routine image restart, scale event, or redeploy from silently applying schema changes. PostgreSQL migration validation in CI remains a disposable-database check; it does not apply migrations to production.
