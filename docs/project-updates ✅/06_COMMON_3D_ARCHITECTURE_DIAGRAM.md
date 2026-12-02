# Shared 3D Ecommerce Architecture Diagram

This is the common architecture reference for all four backend repositories: Auth, Product, Cart/Order and Assistant-Service.

## Open the interactive diagram

Open `06_COMMON_3D_ARCHITECTURE_DIAGRAM.html` from this folder in a browser to explore the floating 3D map. Select a service card to read its responsibility; drag the canvas to rotate the view. The HTML is self-contained and does not require a build step or external JavaScript library.

> GitHub's Markdown preview does not execute interactive HTML. Download/open the HTML file in a browser, or use the Mermaid overview below while browsing the repository.

## Common request and data flow

```mermaid
flowchart LR
    U[Customer] --> FE[Angular Ecommerce]
    FE --> AUTH[Auth Service]
    FE --> AS[Assistant-Service]
    AS -->|validate identity / call APIs| AUTH
    AS --> PS[Product Service]
    AS --> CO[Cart / Order Service]
    PS --> PDB[(Product PostgreSQL)]
    AUTH --> ADB[(Auth PostgreSQL)]
    CO --> CDB[(Cart / Order PostgreSQL)]
    FE --> EV[ML Events]
    PS --> EV
    CO --> EV
    EV --> TRAIN[Assistant ML Pipeline]
    TRAIN -->|reviewed model PR| AS
    AS -->|live intent inference| MODEL[Loaded ML artifact]
    AS -->|CI / release| DOCKER[Docker image]
    DOCKER --> RENDER[Render deployment]
```

## Read the flow in order

1. **Angular Ecommerce** is the customer-facing entry point. It calls backend APIs; it does not directly access service databases.
2. **Auth Service** owns identity, login, JWTs and role claims. Protected cart/order operations require a valid authenticated identity.
3. **Assistant-Service** interprets chat intent and orchestrates API calls. It is not the source of truth for product stock, cart totals or order records.
4. **Product Service** owns catalogue, variants and stock. **Cart / Order Service** owns carts, checkout and order lifecycle. They coordinate through APIs.
5. **Each service owns its PostgreSQL/Supabase data boundary.** Other services use APIs rather than writing directly to another service's tables.
6. **ML Events** captures permitted interaction signals. The separate **Assistant ML Pipeline** reads reviewed training data, trains/evaluates offline and opens a model PR. Live inference runs in Assistant-Service using the approved model artifact.
7. **CI/CD** validates changes, builds/pushes Docker images, deploys to Render and checks health/version. Database migrations remain a separately reviewed operation; a deploy does not imply a migration ran.

## Safety and ownership rules

- Keep secrets and database credentials inside the owning service.
- Do not bypass service APIs with cross-service database writes.
- Validate JWT identity and roles on protected operations.
- Make checkout, cancellation and stock changes safe against retries/duplicates.
- Keep ML training separate from live request handling; use reviewed data and controlled model promotion.
- Treat marketing/personalization signals according to consent, retention and opt-out requirements.
- Review migrations and production data changes separately from application deployment.

## Repository-specific responsibility

| Repository | Primary ownership |
|---|---|
| `backend-auth-service` | Identity, login, JWT and roles |
| `backend-product-service` | Products, variants and inventory |
| `backend-cart-order-service` | Cart, checkout and order lifecycle |
| `Assistant-Service` | Chat, intent detection and orchestration |
| `assistant-ml-pipeline` | Offline training and model-update PRs (separate pipeline repository) |

The same HTML and Markdown files are intentionally copied into the same documentation folder in all four repositories so every team sees one consistent architecture explanation.
