# AI Evolution Roadmap — ML Runtime → LLM → RAG → Agents → n8n

> **Status:** Planning baseline  
> **Owner repository:** `9394113857/Assistant-Service`  
> **Roadmap branch:** `feature/ai-evolution-roadmap`  
> **Base branch:** `main`  
> **Base commit:** `9fe3946a922f9918af1ed13416ab44689f6f86ed`  
> **Working principle:** inspect → design → implement one stage → test → review → merge → deploy → verify.

This document is the staged learning and delivery plan for evolving the existing ecommerce chatbot into a reliable ML-powered, LLM-enabled, knowledge-grounded and tool-using assistant. It is deliberately a roadmap, not an approval to implement every feature at once.

---

## 1. Product vision and outcomes

We have an existing ecommerce ecosystem, not a greenfield chatbot. The roadmap must build on it and preserve working functionality.

### Product outcomes

1. **Reliable intent intelligence:** Assistant-Service actually uses the trained intent model in its live inference path, with transparent model status, confidence handling and safe fallback.
2. **Continuous ML learning:** reviewed feedback and training data improve the model through a reproducible evaluation and release process.
3. **Natural-language intelligence:** an LLM understands flexible requests and produces useful responses without becoming the source of truth for business data.
4. **Grounded answers:** RAG retrieves relevant ecommerce knowledge and authorized live business information.
5. **Controlled actions:** agents can call explicitly registered tools, but backend services retain authorization and transaction ownership.
6. **Workflow automation:** n8n connects approved events and external systems without replacing business microservices.
7. **Visible product experience:** Angular exposes useful chatbot and AI Model Lab capabilities, model health and prediction/evaluation information where appropriate.
8. **Portfolio and learning:** every stage produces a demonstrable, documented engineering outcome that can also support freelance work.

### Guiding architecture

`Angular Ecommerce → Assistant-Service AI Gateway → ML / LLM / Retrieval / Tool Registry → Existing backend services and approved data sources`

n8n is an automation/orchestration integration for event-driven business workflows. It is not the authoritative cart/order service and does not replace Assistant-Service's conversation and permission logic.

---

## 2. Current baseline — verify before changing

The following are repository-level observations and must be rechecked against the current code and live deployment before implementation.

| Area | Known starting point | Required verification |
|---|---|---|
| Assistant-Service | Flask chatbot service; model artifact path includes `models/assistant_intent_model.pkl` | Is the artifact present in the deployed image, loadable, compatible and actually invoked for live predictions? |
| Intent orchestration | Existing rule-based intent detection is in the request path | Trace rule precedence, model invocation, confidence, selected intent and handler execution end to end |
| ML pipeline | Separate `assistant-ml-pipeline` trains and proposes model updates | Verify dataset scope, deduplication, splits, class thresholds, evaluation, artifact provenance and PR lifecycle |
| Training feedback | `assistant_training_logs` is used in the project | Inspect live schema and safe read-only data before changing collection or training logic |
| Angular | Chatbot and AI Model Lab exist | Audit current API contracts, displayed model status, prediction UX and failure states |
| Microservices | Auth, product, cart/order, events, recommendations and feedback services exist | Verify real API contracts, authorization, ownership and production deployment versions |
| Database | Supabase is used across services | Inspect each database/schema before proposing tables, indexes, migrations or vector storage |
| Ranking | Product and recommendation capabilities exist | Establish current ranking logic, signals, metrics and source of truth before changing ranking |

**Important distinction:** a model file existing, a model loading successfully, and a model being used for inference are three different states. Production verification must prove all three independently.

Do not treat an old log, historical PR, model metric or local test as proof of current production behaviour.

---

## 3. Stage 0 — Read-only discovery and baseline

**Goal:** establish the real current system before changing code.

### Lessons to learn
- Repository boundaries and service ownership.
- Request lifecycle tracing in Flask.
- Git branches, PRs, CI and release/deployment flow.
- Difference between local, CI and production state.
- Safe database inspection and API contract review.

### Work
1. Inspect Assistant-Service routes, orchestrator, intent detector, model loader, artifact path, dependencies and tests.
2. Inspect the latest open model-update PRs and identify duplicates/stale candidates; do not merge them blindly.
3. Inspect the ML pipeline's training and evaluation path.
4. Inspect Angular chatbot and AI Model Lab API contracts.
5. Inspect product, cart/order, auth, events, recommendation and feedback contracts.
6. Read database schemas in read-only mode before proposing any schema changes.
7. Capture current health, model metadata, logs and baseline intent test results without exposing secrets.

### Deliverables
- Current-state architecture diagram.
- Request-to-response sequence diagram.
- Model artifact/runtime status report.
- API and data ownership matrix.
- Baseline test/evaluation report.
- Risk and dependency list.

### Exit criteria
- We can identify the exact code path used by a live chat request.
- We know which service owns each business action and data record.
- Unknowns are explicitly listed rather than guessed.

---

## 4. Stage 1 — Make existing ML inference genuinely work

**Priority: FIRST IMPLEMENTATION STAGE**

**Goal:** use the trained intent model in Assistant-Service while preserving proven rule-based behaviour and safe business handling.

### Lessons to learn
- scikit-learn model loading and inference.
- `predict()` vs `predict_proba()`.
- Feature preprocessing and training-serving parity.
- Confidence thresholds and calibration.
- Class labels, unknown intents and out-of-distribution inputs.
- Unit, integration and production smoke tests.
- Model artifact versioning and reproducibility.

### Proposed inference flow

```text
Incoming message
      |
      v
Normalize input and resolve conversation context
      |
      v
Deterministic safety / exact-command rules
      |
      v
ML model prediction + confidence + model version
      |
      v
Rule/ML conflict and confidence resolver
      |
      +---- trusted result ----> existing intent/action handler
      |
      +---- uncertain result --> clarification / safe fallback
      |
      v
Validate action parameters and permissions
      |
      v
Existing backend service (only when authorized)
      |
      v
Response + prediction/feedback telemetry
```

### Implementation requirements
1. Build a single explicit model-loading lifecycle with observable states: `loaded`, `unavailable`, `incompatible`, and `disabled`.
2. Validate artifact existence, expected pipeline interface, feature compatibility and label mapping.
3. Invoke the model on eligible messages and record predicted intent, confidence, model version and inference source.
4. Preserve deterministic rules for safety-sensitive commands and established exact behaviours.
5. Define precedence and conflict handling between rules and ML; never silently let a low-confidence prediction override a trusted rule.
6. Define per-intent confidence policy using evaluation evidence, not an arbitrary universal threshold.
7. Use a safe fallback/clarifying question for low-confidence or unsupported intents.
8. Keep prediction separate from action execution. An intent prediction must never itself authorize an operation.
9. Ensure unavailable model behaviour is explicit and degrades safely to the approved rule-based path.
10. Add tests for loaded model, missing artifact, incompatible artifact, class mapping, confidence boundary, conflicting rules, unknown intent and fallback.
11. Expose non-sensitive model metadata/health for operations and the future Angular AI Model Lab. Never expose model files, secrets or internal paths publicly.
12. Verify the deployed artifact SHA/version and prove that a production request actually used ML inference.

### Deliverables
- Model loader and inference service with tests.
- Documented hybrid rule + ML decision policy.
- Prediction telemetry and model version metadata.
- Deployment/rollback plan.
- Production evidence showing model load **and** actual inference.

### Exit criteria
- Automated tests prove the ML prediction path is invoked.
- Existing supported rule-based flows still pass regression tests.
- Confidence and unknown-intent behaviour is deterministic and safe.
- Production logs/diagnostics prove which model version and inference source served test requests.
- Rollback to the last known-good rule/model configuration is documented.

---

## 5. Stage 2 — ML learning loop and model quality

**Goal:** make model quality improve deliberately over time, not merely retrain on a schedule.

### Lessons to learn
- Dataset quality, label taxonomy and class balance.
- Leakage prevention, train/validation/test separation.
- Precision, recall, macro F1, confusion matrix and per-class metrics.
- Error analysis and human review.
- Experiment tracking, reproducible builds and model registry concepts.
- Drift monitoring and release gates.

### Work
1. Reconcile intent labels across rules, training data, pipeline and runtime handlers.
2. Review examples and ambiguous labels before adding them to training.
3. Preserve deduplication and leakage-safe splitting.
4. Report per-class precision/recall/F1, macro F1, accuracy, confusion matrix and sample counts.
5. Compare a candidate model against the currently deployed model on a fixed evaluation set.
6. Add minimum sample and quality gates per intent; do not promote a model solely because a workflow succeeded.
7. Track dataset snapshot, training code commit, dependency versions, model artifact checksum and evaluation results.
8. Keep training database access read-only; do not allow the training pipeline to mutate production business records.
9. Promote through a reviewed PR and CI. Provide a rollback path.
10. Capture reviewed corrections from chatbot feedback only after privacy, consent, retention and label-quality rules are defined.

### Deliverables
- Versioned evaluation report.
- Model promotion checklist.
- Reproducible artifact metadata.
- Reviewed feedback-to-training workflow.
- Documented retraining and rollback procedure.

### Exit criteria
- Every candidate is evaluated against the same baseline.
- No automatic promotion without quality gates and review.
- Model improvements and regressions can be explained by class and example.

---

## 6. Stage 3 — LLM foundation and provider integration

**Goal:** add flexible language understanding without replacing the ML classifier or business APIs.

### Lessons to learn
- Tokens, context windows, sampling and latency.
- System/developer/user messages and prompt design.
- Structured output and JSON schema validation.
- Tool/function calling.
- Provider abstraction, retries, timeouts and rate limits.
- Privacy, prompt injection and cost controls.
- LLM evaluation and deterministic tests.

### Learning lab
Start with a local model runner such as Ollama for local experimentation, plus one hosted provider's free tier where available. Free tiers, model availability and quotas can change; keep experiments provider-independent and never assume unlimited free production usage.

### Implementation sequence
1. Build a small Python playground outside the production request path.
2. Test prompts, structured JSON, malformed output, timeouts and unsupported requests.
3. Define an LLM provider interface and configuration that can be disabled.
4. Add an LLM response/understanding capability behind Assistant-Service feature flags.
5. Keep ML intent prediction available as a routing signal and evaluation baseline.
6. Use deterministic backend APIs for product, cart and order facts.
7. Add token/latency/error metrics and request limits.
8. Use synthetic or non-sensitive data with free-tier providers unless their data terms have been reviewed and approved.

### Deliverables
- Python LLM playground and learning notes.
- Provider interface and configuration guide.
- Prompt/structured-output test suite.
- LLM evaluation examples and operational limits.

### Exit criteria
- LLM can be enabled/disabled without breaking existing chatbot flows.
- Invalid or unavailable LLM responses fall back safely.
- Business facts are never invented by the model.
- No secrets or private customer data are sent to unapproved providers.

---

## 7. Stage 4 — RAG over existing ecommerce knowledge and data

**Goal:** answer with relevant, traceable information from approved sources.

### Lessons to learn
- Embeddings and vector similarity.
- Document ingestion, chunking and metadata.
- Retrieval, filters, reranking and context assembly.
- Grounded generation and citation/source attribution.
- Retrieval evaluation: recall@k, precision@k and answer faithfulness.
- Access control, freshness, deletion and re-indexing.

### Data-source strategy

**A. Knowledge/document retrieval**
- FAQ and help content.
- Shipping, returns and cancellation policies.
- Product guides and seller documentation.
- Approved website and support documentation.

These may be chunked, embedded and indexed in a vector store after source ownership, freshness and access policy are defined.

**B. Dynamic transactional/business data**
- Products, price and inventory.
- Current cart.
- Customer's orders and tracking state.
- Account-specific information.

Retrieve these through authenticated, authorized existing service APIs. Do not indiscriminately embed private transactional rows into a shared vector index.

### Work
1. Inventory existing tables, documents and APIs first.
2. Decide which content needs semantic retrieval and which requires a live API lookup.
3. Select a vector store only after comparing existing Supabase capabilities, current schemas, operational cost and access requirements.
4. Build ingestion with source ID, version, timestamps and deletion/re-index support.
5. Implement retrieval filters and tenant/user access boundaries.
6. Assemble retrieved context with source metadata.
7. Require the LLM to say when evidence is missing or conflicting.
8. Evaluate retrieval and answer quality with a reviewed question set.
9. Add freshness monitoring and an index rebuild process.

### Deliverables
- Source inventory and data classification.
- RAG ingestion/retrieval service.
- Evaluation dataset and retrieval metrics.
- Source-grounded answer format.
- Index freshness and deletion procedure.

### Exit criteria
- Answers are grounded in retrieved, authorized sources.
- User-specific records cannot leak across users.
- Stale or missing evidence produces a safe clarification or limitation.
- Retrieval quality is measured before broad rollout.

---

## 8. Stage 5 — Controlled tool calling and AI agents

**Goal:** let the assistant complete useful multi-step tasks through approved application capabilities.

### Lessons to learn
- Tool schemas and argument validation.
- Agent state and conversation memory.
- Planning vs execution.
- Idempotency, retries and timeouts.
- Authorization and least privilege.
- Human-in-the-loop approvals.
- Audit logs and action-result verification.
- Agent evaluation and failure recovery.

### Initial tools
- Product search and product details.
- Product comparison and price calculations.
- Cart read and cart calculations.
- Cart update/remove through existing authenticated APIs.
- Order list and order status through existing authenticated APIs.
- FAQ/policy retrieval.
- Safe local calculator.

### Safety rules
1. Tool registry is allowlisted; no arbitrary URL, SQL, shell or code execution.
2. Assistant-Service validates tool name and arguments.
3. Backend services independently enforce authentication, ownership and business rules.
4. Read-only tools can be used without a mutation confirmation where policy allows.
5. Cart mutations require clear user intent and a validated API result.
6. Order placement, cancellation, payment and other consequential actions require explicit confirmation and backend eligibility checks.
7. An LLM saying an action succeeded is not evidence; only the backend response confirms the result.
8. Add idempotency and duplicate-action protection where supported.
9. Log tool name, validated arguments (redacted as needed), actor, outcome and correlation ID.
10. Provide a human handoff/fallback for uncertain or failed actions.

### Agent progression
- **Agent 1 — Shopping assistant:** search, compare, explain and prepare a cart action.
- **Agent 2 — Customer support:** answer policy questions using RAG and retrieve authorized order status.
- **Agent 3 — Seller assistant:** approved catalogue/inventory insights.
- **Agent 4 — Personal productivity assistant:** only after a separate privacy, account-connection and permission design.

### Deliverables
- Tool registry and JSON schemas.
- Authorization/confirmation policy.
- Agent state and failure-handling design.
- Tool-level tests and audit events.
- Demonstration of a multi-step but safely bounded task.

### Exit criteria
- Every action is allowlisted, validated and permission-checked.
- Mutations require the right confirmation.
- Tool results are verified from authoritative services.
- Agent failures cannot bypass business rules or expose another user's data.

---

## 9. Stage 6 — n8n workflow automation and integration

**Goal:** automate cross-system processes after the service contracts and event boundaries are understood.

n8n is introduced as a workflow automation platform, not as a replacement for the chatbot brain, ML pipeline or transactional microservices.

### Lessons to learn
- Triggers, webhooks and schedules.
- HTTP Request, IF, Switch, Merge and Code nodes.
- Credentials and secret management.
- Retries, error branches and execution history.
- Webhook authentication and signature validation.
- Workflow versioning, backups and deployment.
- Queueing, concurrency and operational monitoring.

### Learning setup
- Begin with local self-hosted n8n for learning.
- Persist its data and protect the editor with authentication.
- Keep credentials out of exported workflow JSON and Git.
- Review n8n's current license and commercial terms before offering hosted workflow services to clients.
- Verify current free-tier/model limits before designing a production dependency.

### Initial workflows
1. Feedback webhook → classify/route → notify the responsible team.
2. ML pipeline completion → format evaluation summary → send report.
3. Approved order lifecycle event → customer notification.
4. Low-stock event → seller alert.
5. Scheduled knowledge-source refresh → ingestion job → status report.

### Integration boundaries
- Use signed/authenticated webhooks or service-to-service authentication.
- n8n does not write directly to business tables when an owning service API exists.
- Business microservices remain authoritative for order/cart/payment state.
- Workflow failures are observable and retryable without duplicate business actions.
- Keep workflow exports version-controlled with secrets removed.

### Deliverables
- Local n8n learning environment guide.
- First feedback automation.
- Workflow export and configuration documentation.
- Failure/retry and secret-handling checklist.

### Exit criteria
- Workflows are repeatable, authenticated and observable.
- Retries do not create duplicate side effects.
- Production credentials and personal data are handled safely.
- No critical business rule exists only inside an n8n workflow.

---

## 10. Stage 7 — Ranking, recommendation and website experience

This is a parallel product workstream after the baseline ML/runtime audit, not a reason to delay reliable chatbot inference.

### Lessons to learn
- Search relevance and ranking features.
- Recommendation vs ranking vs filtering.
- Offline metrics: precision@k, recall@k, NDCG and MAP.
- Online metrics: CTR, add-to-cart rate and conversion (with suitable experimentation).
- Cold-start handling and popularity bias.
- Feedback loops and ranking evaluation.

### Proposed ranking progression
1. Establish current product search and recommendation behaviour.
2. Define deterministic relevance: query/category match, availability, price and attributes.
3. Verify the recommendation service contract and event signals.
4. Build an offline ranking evaluation set.
5. Add personalized ranking only when reliable, consented interaction signals exist.
6. Expose ranking explanations/diagnostics in the AI Model Lab where useful.
7. Keep sponsored placement and business priorities transparent and separate from relevance.

### Angular experience
- Chatbot uses Assistant-Service APIs.
- AI Model Lab displays approved training/evaluation/prediction information.
- Model health is informational and does not expose secrets or internal paths.
- Search and recommendation UI consumes authoritative product/recommendation APIs.
- UI work happens in Angular branches only when the backend contract is ready.

### Exit criteria
- Ranking improvements are measured against a baseline.
- Product facts and prices come from product services.
- Angular changes are contract-tested and do not destabilize cart/checkout flows.

---

## 11. Stage 8 — Agentic workflows and personal assistant

**Goal:** progress from a single bounded agent to stateful, multi-step workflows only after the previous stages are reliable.

### Lessons to learn
- Stateful orchestration and graph-based workflows.
- Checkpointing and resumability.
- Multi-agent delegation and shared state.
- Planning, tool selection and verification.
- Human approval gates.
- Memory lifecycle, privacy and deletion.
- Observability, evaluation and cost controls.

### Candidate capabilities
- Shopping research: understand requirements, search, compare and prepare options.
- Customer support: retrieve policy and order information with permissions.
- Seller operations: summarize approved catalogue and inventory signals.
- Personal assistant: calendar, email, reminders and research only through explicitly connected and authorized integrations.

### Guardrails
- Start with one agent and a small set of tools.
- Add multi-agent patterns only when a single-agent workflow demonstrably needs them.
- Do not grant agents unrestricted browser, shell, database or account access.
- Require explicit approval for external communications, purchases, payments, cancellations and other consequential actions.
- Provide visible activity history, permission controls and a reliable stop/hand-off mechanism.

### Exit criteria
- Workflows resume safely after failures.
- Every external side effect is authorized and auditable.
- Memory and connected-account permissions are transparent and controllable.
- Evaluation demonstrates reliability beyond a scripted happy path.

---

## 12. Repository ownership and branch strategy

Use the smallest repository set required for each feature. Do not create synchronized branches in every repository just for naming consistency.

| Repository | Owns |
|---|---|
| `Assistant-Service` | Intent orchestration, model runtime, LLM gateway, RAG orchestration, tool registry, agent policy |
| `assistant-ml-pipeline` | Training data preparation, training, evaluation, artifact generation and model-update PR |
| `Angular-Ecommerce` | Chat UI, AI Model Lab, search/ranking UI and user approval experience |
| `backend-product-service` | Product catalogue, product search and authoritative product facts |
| `backend-cart-order-service` | Cart/order state and transactional rules |
| `backend-auth-service` | Authentication and identity |
| `backend-ml-events-service` | Approved interaction/event collection |
| `backend-ml-recommendation-service` | Recommendation/ranking service capabilities |
| `backend-feedback-service` | Feedback capture and ownership |
| Future automation repository (only if justified) | Sanitized n8n workflow exports, workflow documentation and deployment configuration |

### Branch naming
- Assistant-Service: `feature/ml-runtime-inference`, `feature/llm-provider-gateway`, `feature/rag-knowledge-retrieval`, `feature/agent-tool-registry`.
- ML pipeline: `feature/ml-evaluation-gates` or a matching `ml-model/*` branch for generated model artifacts.
- Angular: `feature/ai-model-lab-observability`, `feature/chatbot-llm-experience`.
- Other services: create a focused branch only when their API contract or implementation must change.

A feature may span repositories, but each repository gets its own branch and PR. Link the PRs and merge backend contracts in dependency order. Never assume a branch name being identical makes the code synchronized.

### Delivery sequence
`feature branch → CI/tests → review → PR → approved merge → release/deploy workflow → production verification`

Do not merge or deploy merely because a branch or PR exists. Preserve the project's existing release policy and explicit approval checkpoints.

---

## 13. Learning method for every stage

Use this repeatable learning cycle:

1. **Learn:** explain the concept in simple terms and study one small example.
2. **Inspect:** find where the concept belongs in our existing repositories.
3. **Design:** agree on the request flow, API contract, data ownership and failure behaviour.
4. **Implement:** make one small feature on a focused branch.
5. **Test:** run unit, integration, regression and security tests relevant to the change.
6. **Verify:** inspect CI, deployment and real runtime evidence.
7. **Document:** add what changed, why, how to test, failure cases and rollback.
8. **Demonstrate:** create a short project demo and portfolio-ready explanation.

For each lesson, maintain:
- Concept and vocabulary.
- Small standalone exercise.
- Our-project application.
- Test cases and expected result.
- Common failure modes.
- Completion evidence.
- Next lesson.

Work in small steps. Prefer one SQL statement or one operational action at a time when database work is required.

---

## 14. Security, privacy and operational requirements

- Never commit API keys, tokens, passwords, database URLs or provider credentials.
- Never expose secrets in logs, prompts, model outputs, Angular bundles or workflow exports.
- Use least-privilege service credentials and authenticated service-to-service calls.
- Enforce user ownership in backend services; never rely on an LLM or Angular alone for authorization.
- Classify data before sending it to an external LLM or embedding provider.
- Do not embed private user/order data into a shared vector index without an explicit access-control and deletion design.
- Protect against prompt injection in retrieved documents and tool outputs.
- Validate all structured LLM output against schemas.
- Apply timeouts, rate limits, retries and cost budgets.
- Record correlation IDs, model/provider versions, tool outcomes and relevant metrics without logging sensitive payloads.
- Maintain rollback and kill-switch controls for ML, LLM, RAG, agents and automations.
- Inspect live database schemas before any migration or table proposal.
- Preserve existing production behaviour until the replacement is tested and approved.

---

## 15. Milestone tracker

Update this table only when evidence exists.

| Milestone | Status | Evidence required |
|---|---|---|
| Stage 0 — discovery baseline | Not started | Architecture and runtime audit |
| Stage 1 — real ML inference | Not started | Tests + production inference evidence |
| Stage 2 — continuous ML quality | Not started | Evaluation gates + reproducible artifact |
| Stage 3 — LLM foundation | Not started | Playground + provider tests |
| Stage 4 — RAG | Not started | Retrieval evaluation + access tests |
| Stage 5 — controlled agents | Not started | Tool tests + approval/audit evidence |
| Stage 6 — n8n automation | Not started | Authenticated workflow + retry evidence |
| Stage 7 — ranking and website | Not started | Ranking baseline + UI/API tests |
| Stage 8 — agentic/personal assistant | Not started | Stateful workflow + permission evaluation |

No stage is complete because code was merely committed. Completion requires its exit criteria and evidence.

---

## 16. Immediate next action

Start with **Stage 0 and Stage 1 only**:

1. Re-audit the current Assistant-Service model loader, intent detector, orchestrator and tests on the latest `main`.
2. Reconcile the open model-update PR backlog and identify the correct candidate artifact.
3. Trace a chat request through the actual inference and handler path.
4. Write the Stage 1 implementation proposal with exact files, tests, compatibility risks and rollback.
5. Wait for review/approval before changing runtime code.

Do not start LLM, RAG, agents or n8n production integration until the existing ML runtime milestone is proven. Learning exercises can happen separately, but they must not destabilize the production chatbot.

**North star:** a reliable existing ML model first; an LLM that understands; RAG that grounds answers in approved data; agents that use safe tools; and n8n that automates dependable workflows.
