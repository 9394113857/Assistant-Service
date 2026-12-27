# Unified Ecommerce Conversation Context & Memory — Architecture and Seven-Stage Roadmap

> **Document type:** Architecture proposal and implementation roadmap  
> **Status:** Proposal only — no implementation approved  
> **Documentation home:** `9394113857/Assistant-Service`  
> **Related application:** `9394113857/Angular-Ecommerce`  
> **Created:** 2026-12-27  
> **Scope:** Shared context across the ecommerce website and its chatbot, including live conversation context, historical conversations, long-term memory, website activity, and context-aware follow-up questions.

---

## 1. Executive summary

The goal is to evolve the existing ecommerce chatbot into a continuous, context-aware assistant that understands relevant activity across **both** the Angular ecommerce website and the chatbot.

A user should be able to:

- Browse products on the website and ask the chatbot about what they viewed.
- Discuss a product, budget, comparison, or discount in chat and continue that discussion later.
- Ask follow-up questions such as “What about 10%?”, “Compare that one”, or “How much will I save?” without repeating all details.
- Add items to a cart or review an order through existing application capabilities, with authoritative backend validation.
- Log out and later log back in to retrieve their own permitted conversation history and relevant context.
- Ask “What did we discuss last time?” and receive an answer grounded in their stored history.
- Receive suggested follow-up questions that change with the live conversation.
- Review, correct where supported, and delete stored conversation history or memories according to defined retention and privacy controls.

This is a **cross-application capability**, not a chatbot-only feature and not a replacement for existing ecommerce microservices.

### Core principle

**One user experience, shared relevant context, clear ownership of data.**

The website and chatbot may contribute context to a shared context layer. However, existing services remain authoritative for authentication, products, inventory, cart, orders, checkout, payments, and recommendations.

This document is a proposal. It does not assert that the proposed tables, APIs, workflows, or features already exist.

---

## 2. Goals, boundaries, and non-goals

### 2.1 Goals

1. Maintain live context within the active conversation.
2. Persist conversation history for authenticated users.
3. Support isolated guest conversations without exposing one guest's data to another.
4. Connect permitted website activity to the correct guest or authenticated identity.
5. Support safe guest-to-account continuity after verified login.
6. Retrieve relevant historical messages, summaries, and memories.
7. Maintain useful long-term memory separately from raw message history.
8. Generate context-aware follow-up questions after assistant responses.
9. Support natural-language product, cart, order, and calculation questions using existing authoritative APIs.
10. Make progress visible through this document's stage checklists and future PR links.

### 2.2 Non-goals for the documentation-only first change

- No application code changes.
- No database schema changes or migrations.
- No production database reads or writes.
- No production service configuration changes.
- No new microservice unless a later architecture review demonstrates a need.
- No immediate LLM, n8n, vector database, or third-party API integration.
- No replacement of existing rule-based chatbot behavior.
- No automatic cart, checkout, cancellation, payment, or account action based only on a generated response or memory.
- No copying authoritative product, inventory, cart, or order records into memory as a substitute for their owning services.

---

## 3. Repository ownership and cross-repository responsibilities

This document belongs in **Assistant-Service** because it is the chatbot orchestration and conversation entry point. The design spans multiple repositories, so implementation must be coordinated rather than treating Assistant-Service as the owner of every feature.

| Repository / system | Expected responsibility | Planned involvement |
|---|---|---|
| `Assistant-Service` | Conversation orchestration, context assembly, history access, memory policy, follow-up orchestration, safe tool routing | Primary orchestration |
| `Angular-Ecommerce` | Website activity capture, chat UI, follow-up display, login/logout lifecycle, user-visible history and memory controls | Frontend integration |
| `backend-auth-service` | Authentication, token validation, account identity and authorization contracts | Identity authority |
| `backend-product-service` | Product details, variants, current prices and inventory | Product authority |
| `backend-cart-order-service` | Cart, checkout, order history, order status and cancellation | Cart/order authority |
| `backend-feedback-service` | Optional feedback collection where relevant; must remain non-blocking | Feedback integration |
| `backend-ml-events-service` | Existing event collection, if its verified contract is suitable | Reuse only after audit |
| `backend-ml-recommendation-service` | Existing recommendation results | Recommendation authority |
| `assistant-ml-pipeline` | Chat-oriented model training/inference pipeline, if applicable | Future intelligence integration |
| `backend-ml-pipeline` | Website/recommendation ML pipeline, if applicable | Future intelligence integration |
| Supabase | Existing application data and any approved context/memory persistence | Database platform, subject to schema audit |

The exact ownership of each event, table, endpoint, and credential must be confirmed during Stage 1. Do not infer production state from repository code alone.

---

## 4. Target architecture overview

### 4.1 High-level system diagram

```mermaid
flowchart TB
    U["User"] --> WEB["Angular Ecommerce Website"]
    U --> CHAT["Chat UI"]

    WEB --> WEV["Website Activity Events"]
    CHAT --> API["Assistant-Service Conversation API"]

    WEV --> CTX["Shared Context Layer"]
    API --> CTX

    CTX --> LIVE["Live Conversation Context"]
    CTX --> HIST["Conversation History"]
    CTX --> MEM["Long-Term Memory"]
    CTX --> SUM["Conversation Summaries"]
    CTX --> RET["Context Retrieval"]

    RET --> AUTHZ["Identity & Permission Checks"]
    AUTHZ --> ASSEMBLY["Context Assembly"]
    ASSEMBLY --> ORCH["Assistant Orchestration"]

    ORCH --> TOOLS["Safe Tool / Existing API Router"]
    TOOLS --> PRODUCT["Product Service"]
    TOOLS --> CART["Cart & Order Service"]
    TOOLS --> AUTH["Auth Service"]
    TOOLS --> RECO["Recommendation Service"]

    ORCH --> RESP["Response Generator"]
    RESP --> FOLLOW["Context-Aware Follow-up Generator"]
    RESP --> STORE["Persist Message / Conversation"]
    FOLLOW --> UI["Chat Answer + Suggested Questions"]
    STORE --> HIST
    STORE --> SUM
    STORE --> MEM
    UI --> CHAT
```

**Interpretation:**

- Website and chat activity enter through their appropriate application boundaries.
- The shared context layer stores and retrieves conversational context, not a shadow copy of every business record.
- Identity and permission checks happen before private context is assembled.
- Assistant orchestration decides whether a response needs a safe calculation, a read-only service lookup, or a confirmed action.
- Follow-up suggestions are grounded in the current conversation and permitted context.
- Memory and summary processing must be bounded, auditable, and governed by user controls.

### 4.2 Context layers

| Context layer | Meaning | Example | Expected lifetime |
|---|---|---|---|
| Live context | Recent turns and active task state | Current laptop comparison and discount question | Active conversation / configured window |
| Conversation history | Persisted user and assistant messages | Full prior discussion from last week | According to retention policy |
| Conversation summary | Compact summary of a conversation or topic | “Compared two laptops; preferred under ₹80,000” | Until updated/deleted under policy |
| Long-term memory | Selected useful facts/preferences | “Usually asks for laptop options under ₹80,000” | Until corrected, expires, or is deleted |
| Website activity context | Recent permitted events from the storefront | Viewed product, search query, cart change | Event-specific retention |
| Authoritative business state | Current product/cart/order facts from owning APIs | Current cart total or order status | Retrieved live; not trusted from memory |

A memory is not a transcript. A summary is not a source of truth for current price, stock, cart, order, or payment state.

---

## 5. End-to-end user and context lifecycle

### 5.1 Main flowchart

```mermaid
flowchart TD
    START["User opens website or chatbot"] --> ID{"Authenticated?"}
    ID -->|Guest| GUEST["Create / resume isolated guest session"]
    ID -->|Logged in| USER["Validate token and resolve account identity"]

    GUEST --> INPUT["Website activity or chat message"]
    USER --> INPUT

    INPUT --> COLLECT["Collect permitted event and conversation context"]
    COLLECT --> RETRIEVE["Retrieve live context and relevant history"]
    RETRIEVE --> GUARD["Check ownership, consent, permissions and freshness"]
    GUARD --> ASSEMBLE["Assemble bounded context"]
    ASSEMBLE --> ANSWER["Generate answer / select safe tool"]
    ANSWER --> VALIDATE["Validate tool result and action permissions"]
    VALIDATE --> SAVE["Persist messages and eligible events"]
    SAVE --> MEMORY["Update summary / eligible memory asynchronously"]
    SAVE --> FOLLOW["Generate relevant follow-up suggestions"]
    MEMORY --> NEXT["Next user turn or later session"]
    FOLLOW --> UI["Display answer and follow-ups"]
    UI --> NEXT

    NEXT --> LOGOUT{"User logs out?"}
    LOGOUT -->|No| INPUT
    LOGOUT -->|Yes| ENDSESSION["Revoke/clear client auth session"]
    ENDSESSION --> RETAIN["Retain server history under account ownership and policy"]
    RETAIN --> RELOGIN["User logs in again later"]
    RELOGIN --> USER
```

### 5.2 Guest, login, logout, and relogin behavior

| Situation | Expected behavior | Security requirement |
|---|---|---|
| Guest starts browsing | Create or reuse a scoped guest identity/session | Guest identifiers must be unguessable and scoped |
| Guest chats | Save guest conversation only if guest persistence is supported and disclosed | Never mix guest sessions |
| Guest logs in | Offer or perform only an explicitly designed, verified association of eligible guest history | Verify account ownership; prevent cross-account attachment |
| Authenticated user chats | Persist under the authenticated account identity | Derive identity from validated credentials, not client-supplied user IDs |
| User logs out | Clear client authentication and stop authenticated access | Do not expose private history after logout |
| User logs in again | Retrieve only that account's permitted conversations and memories | Enforce ownership on every read |
| User asks for history while logged out | Ask them to log in before retrieving private account history | Do not reveal whether another account has a conversation |
| User deletes history/memory | Apply defined deletion semantics and audit the request safely | Deletion must cover dependent summaries/embeddings/caches where applicable |

Guest-to-user linking is a security-sensitive design decision. It must not be implemented by trusting a browser-provided user ID or by blindly merging all guest data.

---

## 6. Seven-stage implementation roadmap

The seven stages below are the proposed delivery sequence. Each stage requires inspection, a written proposal where needed, explicit approval, implementation on feature branches, tests, and user-controlled merge/deployment.

### Stage 1 — Existing architecture and data audit

**Objective:** Establish what already exists before designing new tables or APIs.

**Repositories/systems to inspect:**
- Assistant-Service
- Angular-Ecommerce
- Auth, Product, Cart/Order services
- Existing ML event and recommendation services where relevant
- Supabase schemas and migration histories

**Audit checklist:**
- [ ] Inspect current chat endpoints, routes, services, models, and tests.
- [ ] Verify existing `chat_sessions` and `chat_messages` definitions in code and live database separately.
- [ ] Inspect any existing memory, summary, event, or retrieval implementation.
- [ ] Inspect Angular chat component, session handling, auth state, and website event capture.
- [ ] Map current guest-token and authenticated-token behavior.
- [ ] Inspect API contracts for product, cart, order, and recommendations.
- [ ] Inspect current Supabase tables, columns, constraints, indexes, RLS, policies, and migration heads.
- [ ] Identify duplicated or overlapping tables and responsibilities.
- [ ] Record verified facts separately from assumptions and proposals.

**Deliverables:**
1. Repository-by-repository audit.
2. Current-state architecture diagram.
3. Verified database inventory.
4. API and identity contract map.
5. Gap list with risks and dependencies.

**Example finding format:**

| Area | Verified current state | Gap / question | Decision |
|---|---|---|---|
| Chat history | To be verified | Are sessions/messages already persisted for all required user types? | Reuse or extend after audit |
| Website events | To be verified | Which events are currently emitted and where? | Map before adding events |
| Guest continuity | To be verified | Is guest history safely linkable after login? | Security review required |

**Exit criteria:** No schema proposal is treated as final until code and live schema have been compared.

### Stage 2 — Shared website/chat context contract

**Objective:** Define a consistent, versioned event and context contract that both Angular and Assistant-Service can use.

**Candidate event categories:**

| Event category | Illustrative event | Context fields (conceptual) |
|---|---|---|
| Search | `product_search_performed` | Search text, timestamp, filters |
| Product | `product_viewed` | Product/variant reference, timestamp |
| Comparison | `products_compared` | Product references and comparison fields |
| Cart | `cart_item_added`, `cart_item_removed`, `cart_quantity_changed` | Cart reference, product reference, quantity delta |
| Checkout | `checkout_started`, `checkout_completed` | Checkout/order reference and safe status metadata |
| Order | `order_status_viewed` | Order reference and status timestamp |
| Chat | `chat_message_received`, `assistant_response_sent` | Conversation and message references |
| Follow-up | `followup_suggestion_selected` | Suggestion ID and originating turn |
| Memory | `memory_created`, `memory_updated`, `memory_deleted` | Memory reference and operation type |

**Conceptual event envelope (not an approved API schema):**

```json
{
  "event_id": "server-generated-unique-id",
  "event_type": "product_viewed",
  "event_version": 1,
  "occurred_at": "2026-12-27T12:00:00Z",
  "actor_scope": "authenticated",
  "conversation_id": null,
  "session_reference": "opaque-session-reference",
  "entity_reference": {
    "type": "product",
    "id": "authoritative-product-id"
  },
  "source": "angular-ecommerce",
  "metadata": {
    "page": "product-detail"
  }
}
```

Do not put access tokens, passwords, payment credentials, full delivery addresses, or unnecessary personal data in event metadata.

**Checklist:**
- [ ] Define guest and authenticated actor scopes.
- [ ] Define event names, versions, required fields, and allowed metadata.
- [ ] Define idempotency and duplicate-event handling.
- [ ] Define event ordering and timestamp rules.
- [ ] Define consent, retention, and sensitive-data exclusions.
- [ ] Define how website events are associated with a conversation when relevant.
- [ ] Define how the chatbot may read website context without changing business state.
- [ ] Define how chat-derived context can be surfaced to the website.

**Deliverables:** Shared context contract, event catalog, ownership matrix, and sequence diagrams.

**Exit criteria:** Both applications can agree on the same identity and event semantics without sharing private credentials or duplicating business records.

### Stage 3 — Conversation persistence and continuity

**Objective:** Make conversations reliably resumable across browser refreshes, logout/login, and later visits.

**Expected capabilities:**
- Create, list, open, rename, archive, and continue conversations where supported.
- Store user and assistant messages with ordering and timestamps.
- Maintain conversation ownership and guest scope.
- Support pagination for long histories.
- Restore the correct active conversation after reload.
- Prevent private history access from guest or another account.
- Define behavior for deleted, expired, archived, or inaccessible conversations.

**Example journey:**

1. User logs in and asks: “Find a gaming laptop below ₹80,000.”
2. Assistant replies with relevant products.
3. User asks: “Compare the first two.”
4. Conversation and messages are persisted.
5. User logs out.
6. User logs in later and opens “Laptop shopping.”
7. Assistant retrieves the selected conversation and can continue from its permitted context.

**Checklist:**
- [ ] Verify current session/message schema and APIs.
- [ ] Define conversation ownership and guest identity.
- [ ] Define message ordering, pagination, and idempotency.
- [ ] Define safe login/logout/relogin behavior.
- [ ] Define history UI and access guards.
- [ ] Add authorization and cross-user isolation tests.
- [ ] Add retention, archive, and deletion behavior.

**Deliverables:** Conversation lifecycle contract, API proposal, frontend journey, and security test plan.

### Stage 4 — Long-term memory and conversation summaries

**Objective:** Retain selected useful information without treating every message as permanent memory.

**Memory examples:**

| Conversation evidence | Candidate memory | Handling |
|---|---|---|
| “My budget for this laptop search is ₹80,000.” | Budget for this shopping task | Task-scoped; expires or is superseded |
| Repeated requests for gaming laptops | Gaming-laptop interest | Candidate preference; avoid overgeneralizing |
| “For this comparison, use 10% discount.” | Discount assumption for this comparison | Conversation-scoped, not global |
| User corrects an earlier preference | Updated preference | Replace or mark old fact superseded |
| User asks a one-time arithmetic question | Usually no long-term memory needed | Keep in conversation history only |

**Memory categories:**
- Preference memory: product categories, comparison preferences, preferred answer format.
- Task memory: current budget, active comparison, unresolved shopping goal.
- User-provided stable facts: only when useful and appropriate to retain.
- Conversation summaries: compressed topic history, not independent truth.
- Explicitly temporary facts: expire after a defined period or task completion.

**Conceptual memory lifecycle:**

```mermaid
flowchart TD
    MSG["Persisted conversation messages"] --> CAND["Identify candidate facts"]
    CAND --> POLICY["Apply privacy, relevance and confidence policy"]
    POLICY --> REVIEW{"Eligible to retain?"}
    REVIEW -->|No| HISTORY["Keep only in conversation history"]
    REVIEW -->|Yes| DEDUPE["Deduplicate and compare existing memories"]
    DEDUPE --> WRITE["Create / update / supersede memory"]
    WRITE --> EXPIRY["Apply scope and expiry"]
    EXPIRY --> RETRIEVE["Retrieve only when relevant"]
    RETRIEVE --> CORRECT["Allow correction and deletion"]
```

**Checklist:**
- [ ] Define what is and is not eligible for memory.
- [ ] Define confidence, source, timestamps, scope, and expiry.
- [ ] Define conflict resolution when a user changes a preference.
- [ ] Define deduplication and superseding behavior.
- [ ] Define user visibility, correction, and deletion controls.
- [ ] Ensure sensitive information is not inferred or stored without an explicitly approved policy.
- [ ] Ensure memory processing does not block a normal chatbot response.
- [ ] Define summary generation and refresh triggers.

**Deliverables:** Memory policy, summary policy, conceptual data model, lifecycle tests, and privacy controls.

### Stage 5 — Historical context retrieval and context assembly

**Objective:** Retrieve the smallest relevant set of current and historical context for each user turn.

**Retrieval priority:**
1. Current user message and immediate conversation turns.
2. Active task state in the current conversation.
3. Relevant messages in the same conversation.
4. Relevant conversation summaries.
5. Relevant long-term memories.
6. Recent permitted website activity.
7. Live authoritative service lookups when the question requires current business data.

**Example:**

User: “What was the price we discussed last week?”

Expected process:
1. Authenticate the user.
2. Search only that user's permitted conversation history.
3. Find the relevant laptop discussion and its timestamp.
4. Retrieve the message/summary showing the discussed ₹75,000 price.
5. Explain that this was the previously discussed price.
6. If the user asks for today's price, query Product Service rather than trusting the historical message.

**Context assembly safeguards:**
- Enforce account ownership before retrieval.
- Use bounded message windows and context budgets.
- Track source references and timestamps.
- Distinguish historical facts from current live data.
- Handle missing, ambiguous, stale, or conflicting results transparently.
- Never retrieve another user's context based on a guessed ID.
- Avoid adding unrelated personal or website activity to a response.

**Checklist:**
- [ ] Define retrieval query types and filters.
- [ ] Define relevance scoring and recency rules.
- [ ] Define context token/size budgets.
- [ ] Define source attribution and freshness labels.
- [ ] Define exact-match retrieval for explicit history questions.
- [ ] Evaluate keyword search first; consider embeddings/vector retrieval only if justified.
- [ ] Add cross-user access and stale-context tests.
- [ ] Add retrieval audit metadata without logging sensitive message content unnecessarily.

**Deliverables:** Retrieval design, context assembly contract, evaluation dataset, and authorization tests.

### Stage 6 — Live conversation intelligence and contextual follow-up questions

**Objective:** Maintain coherent multi-turn conversations and suggest useful next questions based on the actual conversation state.

**Expected behavior:**
- Resolve references such as “that one”, “the second laptop”, “same budget”, and “what about 10%?”
- Carry forward relevant entities and parameters.
- Recognize when the user changes the subject.
- Ask a clarification question when the target is ambiguous.
- Generate a small number of relevant follow-ups after an answer.
- Refresh suggestions after each turn.
- Avoid suggestions for actions that are unavailable, unauthorized, or unsafe.
- Allow the user to select a suggestion as their next message.

**Example conversation:**

| Turn | User / assistant exchange | Context carried forward |
|---|---|---|
| 1 | User: “Show gaming laptops below ₹80,000.” | Category = gaming laptop; budget ceiling = ₹80,000 |
| 2 | Assistant: “Gaming Laptop Pro is ₹75,000.” | Candidate product = Gaming Laptop Pro; price = ₹75,000 at response time |
| 3 | User: “What about 10% discount?” | Resolve discount against the discussed ₹75,000 price |
| 4 | Assistant: “10% is ₹7,500; illustrative discounted total is ₹67,500.” | Calculation result, clearly not an applied promotion |
| 5 | User: “Can I add it to my cart?” | Resolve “it” to Gaming Laptop Pro; check identity and live cart API |
| 6 | Assistant: “Please log in to add it.” (if guest) | Do not modify cart |

**Follow-up examples after the product answer:**
- “Compare it with the ₹55,000 laptop.”
- “What would a 10% discount look like?”
- “Is another colour available?”
- “Can I add it to my cart?”

**Follow-up examples after the discount calculation:**
- “What about 15%?”
- “Compare the original and discounted prices.”
- “Is this an actual available promotion?”
- “Show me the product details.”

**Follow-up generation flow:**

```mermaid
flowchart TD
    TURN["New user message"] --> PARSE["Resolve intent, entities and references"]
    PARSE --> STATE["Update live conversation state"]
    STATE --> ANSWER["Generate answer / call approved tool"]
    ANSWER --> RESULT["Validate result and explain source"]
    RESULT --> CANDIDATES["Generate candidate follow-up questions"]
    CANDIDATES --> FILTER["Filter for relevance, permissions and safety"]
    FILTER --> DISPLAY["Display 2–4 useful suggestions"]
    DISPLAY --> SELECT{"User selects a suggestion?"}
    SELECT -->|Yes| TURN
    SELECT -->|No| FREE["User types a new message"]
    FREE --> TURN
```

**Checklist:**
- [ ] Define conversation state and entity resolution.
- [ ] Define follow-up response contract.
- [ ] Define suggestion count, relevance, and freshness.
- [ ] Define follow-up selection telemetry.
- [ ] Ensure suggestions are not fabricated capabilities.
- [ ] Test pronouns, references, topic changes, and ambiguous requests.
- [ ] Test follow-ups after tool errors and unavailable data.
- [ ] Keep follow-ups optional and never block message sending.

**Deliverables:** Live-context contract, follow-up UX proposal, evaluation examples, and regression tests.

### Stage 7 — Website integration, tools, rollout, and observability

**Objective:** Connect the context system to real ecommerce capabilities safely and roll it out incrementally.

**Website-to-chat examples:**

| Website action | Chatbot experience |
|---|---|
| User views Gaming Laptop Pro | “Would you like details about the laptop you just viewed?” |
| User searches below ₹80,000 | “I can compare options within your recent budget.” |
| User adds a product to cart | “Would you like me to summarize your current cart?” |
| User opens order details | “Would you like an explanation of this order's status?” |

**Chat-to-website examples:**

| Chat discussion | Permitted website/context behavior |
|---|---|
| User compares two products | Keep product references available for the comparison UI |
| User discusses a budget | Offer relevant product filtering; do not silently apply filters unless the UI/action is explicitly requested |
| User asks for a cart total | Fetch current cart from Cart/Order Service |
| User asks to add an item | Require authentication and use the existing cart API |
| User asks to cancel an order | Check eligibility and require explicit confirmation before the existing cancellation flow |

**Tool and data authority rules:**

| Request | Source of truth / execution |
|---|---|
| Arithmetic such as 250 + 350 | Safe deterministic calculator |
| Current product price | Product Service |
| Current stock/variant availability | Product Service |
| Current cart contents and total | Cart/Order Service |
| Order history and status | Cart/Order Service |
| Authentication and account identity | Auth Service / validated credentials |
| Recommendations | Recommendation Service, after contract verification |
| Previous conversation wording | Persisted conversation history |
| Stable preference | Approved memory record, subject to user controls |

**Checklist:**
- [ ] Map Angular events to the approved event contract.
- [ ] Connect website context to the correct guest/account scope.
- [ ] Integrate read-only product/cart/order context first.
- [ ] Add write actions only with permission, confirmation, and authoritative API validation.
- [ ] Verify response contracts and error handling for every service.
- [ ] Add observability for latency, retrieval quality, tool success/failure, and follow-up selection.
- [ ] Define feature flags and staged rollout.
- [ ] Add privacy, retention, deletion, and incident procedures.
- [ ] Run end-to-end tests across guest, login, logout, and relogin journeys.
- [ ] Document operational ownership and rollback steps.

**Deliverables:** Website/chat integration, approved tool contracts, staged rollout plan, dashboards/logging requirements, and end-to-end evidence.

---

## 7. Proposed conceptual data model — subject to Stage 1 audit

The names below are **candidates only**. Existing tables must be inspected and reused or extended where appropriate. No table is approved by this document.

| Candidate table | Conceptual purpose | Important design considerations |
|---|---|---|
| `chat_sessions` (known candidate) | Conversation/session metadata | Verify current definition, owner, guest scope, status, timestamps |
| `chat_messages` (known candidate) | Ordered user/assistant messages | Verify role, content, metadata, idempotency, retention |
| `user_context_events` | Website/chat activity event stream | Versioned event type, actor scope, source, timestamp, safe metadata |
| `user_ai_memories` | Selected persistent memory records | Owner, category, scope, source, confidence, expiry, deletion |
| `conversation_summaries` | Conversation/topic summaries | Conversation reference, summary version, generated timestamp |
| `memory_extraction_logs` | Memory processing audit | Operation, outcome, model/policy version; avoid raw sensitive content |
| `context_retrieval_logs` | Retrieval observability | Query category, source references, latency, outcome; minimize content |
| `chat_followup_suggestions` | Suggested follow-up records when persistence is useful | Conversation/message reference, suggestion text, status, expiry |
| `chat_user_preferences` | Explicit chat UX preferences | Separate explicit settings from inferred memories |

### 7.1 Conceptual relationships

```mermaid
erDiagram
    ACCOUNT ||--o{ CHAT_SESSION : owns
    CHAT_SESSION ||--o{ CHAT_MESSAGE : contains
    ACCOUNT ||--o{ USER_CONTEXT_EVENT : generates
    ACCOUNT ||--o{ USER_AI_MEMORY : owns
    CHAT_SESSION ||--o{ CONVERSATION_SUMMARY : summarized_as
    CHAT_MESSAGE ||--o{ CHAT_FOLLOWUP_SUGGESTION : produces
    ACCOUNT ||--o{ CONTEXT_RETRIEVAL_LOG : requests

    ACCOUNT {
        string account_reference
    }
    CHAT_SESSION {
        string session_reference
        string owner_scope
        datetime created_at
    }
    CHAT_MESSAGE {
        string message_reference
        string role
        datetime created_at
    }
    USER_CONTEXT_EVENT {
        string event_reference
        string event_type
        datetime occurred_at
    }
    USER_AI_MEMORY {
        string memory_reference
        string category
        datetime expires_at
    }
    CONVERSATION_SUMMARY {
        string summary_reference
        int version
    }
    CHAT_FOLLOWUP_SUGGESTION {
        string suggestion_reference
        string status
    }
    CONTEXT_RETRIEVAL_LOG {
        string retrieval_reference
        string outcome
    }
```

This diagram is conceptual. It does not specify physical foreign keys, column types, indexes, RLS policies, or actual live database relationships.

### 7.2 Database review requirements before any migration

- Inspect live schema and migration history.
- Verify the database/project that owns each table.
- Compare ORM models, migration files, and live definitions.
- Review primary keys, foreign keys, unique constraints, indexes, nullability, and delete behavior.
- Review RLS status and policies; do not assume RLS is enabled.
- Check data volumes and existing records.
- Identify existing tables that already satisfy a proposed responsibility.
- Define backup, validation, rollback, and authorization procedures.
- Prepare additive migrations only after explicit approval.
- Never use a documentation proposal as authorization to apply a production migration.

---

## 8. API and integration concepts — not final contracts

These are logical operations to investigate, not claims that endpoints currently exist.

| Logical operation | Purpose | Access |
|---|---|---|
| Create/resume conversation | Start or continue a conversation | Guest-scoped or authenticated |
| List conversations | Show permitted history | Authenticated; guest only within own scope |
| Get conversation messages | Retrieve a conversation page | Owner only |
| Send message | Submit a user turn and receive answer | Scoped identity |
| Get follow-up suggestions | Retrieve suggestions for the latest answer | Same conversation owner |
| Record website event | Submit approved activity event | Scoped session/account |
| Get relevant context | Retrieve context for assistant orchestration | Internal authorized flow |
| List memories | Show user-visible stored memories | Authenticated owner |
| Correct/delete memory | User control over memory | Authenticated owner |
| Delete conversation | Apply defined history deletion policy | Owner, with dependent data cleanup |

### API design requirements

- Derive authenticated identity from validated server-side credentials.
- Never trust a client-supplied account ID as authorization.
- Validate guest session scope and expiration.
- Use idempotency for retried writes.
- Paginate long conversation history.
- Version public contracts.
- Return explicit errors for unauthorized, expired, missing, or deleted resources.
- Avoid exposing internal memory extraction prompts, secrets, or other users' data.
- Separate read operations from write/action operations.
- Apply rate limits and payload size limits.

---

## 9. Worked end-to-end examples

All names, prices, IDs, and calculations below are illustrative examples, not live catalog or database claims.

### Example A — Website browsing becomes useful chat context

1. User opens Gaming Laptop Pro on the website.
2. Angular emits a permitted `product_viewed` event.
3. User opens the chatbot and asks: “Is this good for gaming?”
4. Assistant resolves “this” to the product reference from the current permitted website context.
5. Assistant fetches current product details from Product Service.
6. Assistant answers using current service data.
7. Suggested follow-ups might be:
   - “Compare it with another laptop.”
   - “What is its current price?”
   - “Is another colour available?”
   - “Can I add it to my cart?”

### Example B — Chat discussion continues on a later visit

1. User: “I want a gaming laptop below ₹80,000.”
2. Assistant: “Gaming Laptop Pro is listed at ₹75,000.”
3. User: “Calculate 10% off.”
4. Assistant: “10% of ₹75,000 is ₹7,500; the arithmetic result is ₹67,500 before any actual promotion, taxes, or delivery charges.”
5. Conversation is saved.
6. User logs out and returns later.
7. After login, user asks: “What was the laptop price we discussed?”
8. Assistant retrieves the user's permitted history and answers: “We discussed ₹75,000 for Gaming Laptop Pro.”
9. If user asks for the current price, Assistant-Service queries Product Service again.

### Example C — Context-aware follow-ups

User: “Compare Gaming Laptop Pro and Laptop.”

Assistant compares the current product records and suggests:
- “Which has more storage?”
- “Which is cheaper?”
- “Show the price difference.”
- “Which fits my ₹80,000 budget?”

User selects: “Show the price difference.”

The assistant resolves the two product references from the current conversation, fetches current prices if freshness is needed, calculates the difference, and returns the result. It then refreshes follow-up suggestions.

### Example D — Cart total must be live

User: “How much is my cart worth?”

Expected flow:
1. Validate the current guest/authenticated session.
2. Retrieve cart from Cart/Order Service.
3. Read item prices and quantities from the authoritative response.
4. Calculate subtotals and totals according to the service's pricing contract.
5. Include tax, delivery, or discounts only when the owning service provides the applicable values.
6. Explain the breakdown and timestamp/source.
7. Do not use an old memory or conversation summary as the current cart total.

Illustrative cart:

| Product | Unit price | Quantity | Subtotal |
|---|---:|---:|---:|
| Gaming Laptop Pro | ₹75,000 | 1 | ₹75,000 |
| Laptop | ₹55,000 | 1 | ₹55,000 |
| **Illustrative item total** | | **2** | **₹1,30,000** |

The actual cart total may differ because of current cart contents, delivery charges, taxes, discounts, or service rules.

### Example E — Guest asks for private history

Guest: “Show me what I ordered last month.”

Assistant: “Please log in to access your order history.”

The system must not reveal whether another account has an order, conversation, or memory.

### Example F — User changes their preference

Earlier: “Keep this laptop comparison below ₹80,000.”

Later: “Actually, increase my budget to ₹1,00,000.”

The active task context should update. The old budget must not silently override the new instruction. Whether the new value becomes long-term memory depends on the memory policy and user controls.

### Example G — Action requires confirmation

User: “Cancel my order.”

Assistant checks the order through Cart/Order Service and explains eligibility. It asks for the required explicit confirmation. No cancellation occurs before confirmation. After confirmation, the assistant calls the existing service and reports success only after validating its response.

---

## 10. Follow-up question quality and behavior requirements

A useful follow-up must be:

- Relevant to the last answer and current task.
- Grounded in known entities, values, and service results.
- Short, understandable, and non-repetitive.
- Optional; the user can always type a different message.
- Safe: no suggestion should bypass login, permission, confirmation, or business rules.
- Fresh: suggestions should be regenerated when the conversation state changes.
- Honest: do not suggest unsupported features as if they are available.

### Suggested evaluation cases

| Test case | Input pattern | Expected behavior |
|---|---|---|
| Reference resolution | “What about the second one?” | Resolve second item from the current comparison |
| Carry-forward calculation | “Now 15%” | Apply 15% to the correct previously discussed base |
| Topic change | “Now show my orders” | Switch intent; require authentication |
| Ambiguous reference | “Add that one” after multiple products | Ask which product if ambiguous |
| Historical recall | “What did we discuss last week?” | Search only permitted history |
| Freshness | “What is its price now?” | Fetch current product price |
| Guest privacy | “Show my old orders” while logged out | Ask user to log in |
| Action safety | “Cancel it” | Resolve order, check eligibility, ask confirmation |
| Tool failure | Cart API unavailable | Explain unavailable live data; do not invent a total |
| Suggestion quality | Follow-up after a failed API call | Do not suggest an action that depends on unavailable capability |

---

## 11. Privacy, security, and reliability requirements

### Identity and authorization
- Every conversation, memory, summary, and event must have an explicit owner/scope model.
- Authenticated identity must be derived from validated credentials.
- Every read, update, and delete must enforce ownership.
- Guest sessions must be isolated and have explicit expiry rules.
- Guest-to-account linking must be verified and auditable.

### Data minimization
- Store only context that has a defined product purpose.
- Exclude passwords, tokens, payment credentials, and unnecessary sensitive data.
- Avoid storing full addresses or contact information in memory.
- Separate explicit user preferences from inferred candidate memories.
- Use expiry for temporary shopping/task context.

### User control
- Provide a way to inspect and delete conversations and stored memories.
- Define whether deleting a conversation also deletes its summaries, embeddings, derived memories, and cached copies.
- Respect retention and deletion requests across background processing.
- Do not claim deletion until dependent stores have been handled and verified.

### Reliability
- Do not let memory extraction failure block normal chat responses.
- Use idempotency for message/event writes.
- Handle duplicate and out-of-order events.
- Label stale historical values as historical.
- Query authoritative services for current business facts.
- Record tool failures and avoid fabricated success messages.
- Add feature flags and rollback plans for each rollout stage.

---

## 12. Testing strategy and acceptance criteria

### Unit tests
- Conversation state updates.
- Reference/entity resolution.
- Memory eligibility and expiry.
- Summary update rules.
- Follow-up relevance filters.
- Calculator correctness.
- Context assembly size and source ordering.

### API/security tests
- Authenticated owner can access their own history.
- Another account cannot access it.
- Guest cannot access authenticated history.
- Expired guest session cannot be reused.
- Client-supplied user ID cannot override token identity.
- Deletion handles derived records and caches.
- Rate limits and payload validation work.

### Integration tests
- Angular event reaches the approved context contract.
- Website product view can be referenced in chat.
- Chat-selected product references can be used by the website UI.
- Cart totals come from Cart/Order Service.
- Current product prices come from Product Service.
- Logout clears client auth state.
- Relogin restores only the same account's authorized history.
- Follow-up selection becomes the next chat turn.

### End-to-end acceptance journey
- [ ] Guest browses a product.
- [ ] Guest asks the chatbot about the viewed product.
- [ ] Guest cannot access private order or conversation history.
- [ ] User logs in through the existing authentication flow.
- [ ] Authenticated user starts a conversation.
- [ ] Assistant answers with live product data.
- [ ] Follow-up suggestions match the answer.
- [ ] User selects a follow-up and context is retained.
- [ ] Website activity and chat context remain associated with the correct account.
- [ ] Conversation is persisted.
- [ ] User logs out and private access is stopped.
- [ ] User logs in again and retrieves their own history.
- [ ] Historical question is answered from stored evidence.
- [ ] Current-price question triggers a live product lookup.
- [ ] User can inspect and delete permitted stored history/memory.
- [ ] No cross-user or cross-guest context leakage occurs.

---

## 13. Rollout, PR, and change-management rules

1. Read-only audit first.
2. Document verified current state and gaps.
3. Present the proposed contracts and schema changes.
4. Wait for explicit approval.
5. Create a feature branch in the owning repository.
6. Keep each PR focused and cross-reference related PRs.
7. Add tests and migration validation before any production migration.
8. User reviews and merges PRs.
9. Apply migrations only through the approved guarded workflow, with backup and verification.
10. Deploy only after the agreed merge/release process.
11. Verify production behavior without claiming success from CI alone.
12. Update this roadmap's progress tracker and evidence links after each completed stage.

**No direct main-branch edits, production database modifications, merges, tags, or deployments are authorized by this proposal.**

### Future PR ownership map

| Work item | Primary repository | Related repository |
|---|---|---|
| Conversation API and context orchestration | Assistant-Service | — |
| Conversation persistence/migrations | Assistant-Service (after database ownership verification) | — |
| Website activity capture | Angular-Ecommerce | — |
| Chat history and follow-up UI | Angular-Ecommerce | Assistant-Service |
| Auth/guest identity contract | Assistant-Service | Angular-Ecommerce, backend-auth-service |
| Product/cart/order context tools | Assistant-Service | Existing owning services |
| ML-based retrieval or response enhancement | To be decided after audit | ML pipeline repositories |
| Recommendation-aware context | Assistant-Service | backend-ml-recommendation-service |
| Optional feedback | Existing feedback integration | backend-feedback-service |

---

## 14. Progress tracker

This tracker is the single high-level status view for this roadmap. Update it only when there is verifiable evidence (merged PR, test result, migration verification, or deployment check).

| Stage | Status | Evidence / PR | Notes |
|---|---|---|---|
| Documentation baseline | In review | This documentation PR | Architecture proposal only |
| 1. Existing architecture and data audit | Not started | — | Read-only |
| 2. Shared website/chat context contract | Not started | — | Contract design |
| 3. Conversation persistence and continuity | Not started | — | Guest/login/logout/relogin |
| 4. Long-term memory and summaries | Not started | — | User controls and expiry |
| 5. Historical context retrieval | Not started | — | Relevance and authorization |
| 6. Live context and follow-up questions | Not started | — | Dynamic suggestions |
| 7. Website integration and rollout | Not started | — | Existing APIs and safe actions |

### Status definitions

- **Not started:** No audit or implementation evidence yet.
- **In progress:** Work has started on an approved branch/PR.
- **In review:** PR is open and awaiting review/merge.
- **Merged:** User-approved PR has been merged.
- **Verified:** Required tests and runtime/database checks passed.
- **Blocked:** A dependency or unresolved issue prevents safe progress.
- **Deferred:** Explicitly postponed by decision.

Do not mark a stage complete merely because its proposal or code has been written.

---

## 15. Immediate next step

**Stage 1: read-only architecture audit.**

Start with:
1. Assistant-Service current chat routes, models, services, tests, and migrations.
2. Angular-Ecommerce chat UI, authentication lifecycle, guest handling, and activity tracking.
3. Existing Supabase schemas and migration heads.
4. Existing backend API contracts for products, cart, orders, authentication, and recommendations.

The first audit output must distinguish:
- Verified implementation.
- Repository-only evidence.
- Live database evidence.
- Missing functionality.
- Unverified assumptions.
- Proposed changes.

Only after the audit should we finalize database schemas, API contracts, and implementation PR boundaries.

---

## 16. Decision log

| Date | Decision | Status |
|---|---|---|
| 2026-12-27 | Plan a shared context system across Angular website and chatbot | Proposed |
| 2026-12-27 | Include live conversation context, historical retrieval, long-term memory, summaries, and contextual follow-ups | Proposed |
| 2026-12-27 | Keep existing business services authoritative for product/cart/order state | Proposed architecture rule |
| 2026-12-27 | Complete read-only audit before code or schema changes | Agreed working sequence |
| 2026-12-27 | Keep this roadmap in Assistant-Service and coordinate frontend work with Angular-Ecommerce | Proposed documentation ownership |

**End state:** A secure ecommerce assistant that can understand what the user is doing on the website, what they are discussing in chat, what they previously discussed, and what useful next question to ask — while respecting identity, privacy, freshness, and existing service ownership.
