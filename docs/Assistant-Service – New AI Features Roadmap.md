# Assistant-Service – Complete Architecture Audit, ML Runtime Integration & New AI Features Roadmap

We are continuing development of my existing Angular-Ecommerce and Assistant-Service ecosystem.

I want you to act as my technical architect, senior Python/Flask engineer, ML engineer and system integration reviewer.

## 1. Repositories to inspect

Inspect these five repositories thoroughly:

1. `9394113857/Assistant-Service`
2. `9394113857/assistant-ml-pipeline`
3. `9394113857/backend-ml-events-service`
4. `9394113857/backend-ml-pipeline`
5. `9394113857/backend-ml-recommendation-service`

The Angular-Ecommerce frontend must also be included in the next audit phase.

Do not assume repository code represents the actual production database or deployment state.

## 2. Important existing finding: Model artifact vs runtime inference

We identified an important architectural question.

Assistant-Service loads an ML model artifact (`assistant_intent_model.pkl`), but the inspected runtime intent-detection path appears to use `rule_v4`.

Therefore, investigate whether:

- The trained model is actually being used for runtime predictions.
- The model is only loaded but not invoked.
- Rule-based detection takes precedence over ML predictions.
- ML predictions are logged but not used to select actions.
- Model confidence scores and intent predictions are connected to the actual chatbot response flow.
- The deployed artifact is the latest successfully trained artifact.
- The model version recorded in logs matches the artifact used at runtime.

Do not assume model deployment means model inference is active.

We need a clear architecture showing:

`User Message → Intent Detection → Rule-Based Logic / ML Prediction → Validation → Action Selection → Backend API → Response → Feedback Logging`

Recommend an appropriate hybrid architecture without removing existing working rule_v4 functionality prematurely.

## 3. New proposed feature: AI-powered tools and real-time calculations

Add this as a new feature proposal.

The chatbot should eventually understand natural-language requests and invoke actual application capabilities.

Examples:

### A. Calculator integration

User: "What is 250 + 350?"

Expected:
- Detect calculation intent.
- Extract mathematical expression.
- Invoke a safe calculator tool.
- Return the result.

### B. Smart cart calculation

User: "How much is my cart worth?"

Expected:
1. Identify the authenticated or guest session.
2. Fetch the current cart through the existing Cart/Order service.
3. Retrieve all cart items.
4. Calculate each item's subtotal.
5. Calculate total quantity.
6. Calculate the grand total.
7. Include applicable discounts, taxes or delivery charges only when the backend provides them.
8. Return a readable breakdown.

Example:

| Product | Unit Price | Quantity | Subtotal |
|---|---:|---:|---:|
| Product A | ₹500 | 2 | ₹1,000 |
| Product B | ₹300 | 3 | ₹900 |

Total quantity: 5  
Grand total: ₹1,900

These are illustrative values, not actual database records.

### C. Additional natural-language cart requests

Support future requests such as:

- "How many products are in my cart?"
- "What is the total quantity?"
- "Which is the most expensive item?"
- "What is the cheapest item?"
- "Remove the second product."
- "Increase the quantity of this product."
- "How much will I save if I apply this discount?"

Any cart modification must use the existing backend APIs and ownership/session validation. Never assume an action succeeded without checking its API response.

### D. Order intelligence

Propose capabilities such as:
- Show my orders.
- Track an order.
- Check cancellation eligibility.
- Cancel an order after explicit confirmation.
- Check whether cancelled quantities were restored.
- Explain order status and lifecycle.

No real order placement, payment, cancellation or other consequential operation without the required user confirmation.

### E. Product intelligence

Propose:
- Product comparisons.
- Price comparisons.
- Discount and savings calculations.
- Alternatives within a budget.
- Recommendations using actual product and recommendation service data.

## 4. New proposed architecture: Hybrid AI action engine

Evaluate an architecture with these logical components:

1. Intent Detection Engine
2. Rule-Based Intent Engine
3. ML Intent Prediction Engine
4. Confidence and Conflict Resolver
5. Conversation Context Manager
6. Entity and Parameter Extractor
7. Tool/Action Registry
8. Permission and Confirmation Validator
9. Backend API Execution Layer
10. Response Generator
11. Feedback and Training Data Logger

The architecture must distinguish between:

- Intent detection
- Understanding entities and parameters
- Selecting an action
- Executing an API/tool
- Validating the result
- Generating a response

An intent prediction alone must never execute an action.

Evaluate whether the calculator should be a safe local tool and whether cart/order/product calculations should use authoritative backend data.

## 5. Existing database-first requirement

Before suggesting any new Supabase tables or migrations:

- Inspect the existing Supabase schema.
- Inspect tables, columns, constraints, indexes and relationships.
- Inspect existing data and row counts.
- Identify existing conversation, training and feedback storage.
- Check whether existing tables already support the proposed features.
- Identify missing fields only after the inspection.

Existing Assistant-Service tables identified in repository code include:

- `chat_sessions`
- `chat_messages`
- `assistant_training_logs`

These are repository findings, not yet confirmed live database facts.

Website ML-related repository definitions include:

- `user_events`
- `recommendations`

Verify their actual database locations and live schemas.

Do not create duplicate tables.

## 6. Three architecture plans

Prepare three separate architecture plans:

**Plan A – Existing Production Architecture**
- Angular frontend
- Assistant-Service
- Existing microservices
- Supabase databases
- Existing chatbot rule_v4
- Existing ML artifact and training pipeline

**Plan B – ML Runtime Integration**
- Model training
- Model artifact generation
- Artifact update/PR process
- Artifact delivery to Assistant-Service
- Runtime model loading
- Actual ML inference
- Rule/ML conflict resolution
- Model version tracking
- Human-reviewed feedback loop

**Plan C – Proposed AI-powered Ecommerce Assistant**
- Hybrid rule + ML detection
- Context-aware conversation
- Calculator and tools
- Cart intelligence
- Product intelligence
- Order intelligence
- Recommendation intelligence
- Future RAG
- Future AI Agents and Agentic AI
- Future n8n workflow integration

Clearly distinguish existing, partially implemented, missing and proposed components.

## 7. Interactive architecture visualization

Create an interactive 3D architecture explorer covering the ecosystem.

Required features:
- 360-degree rotation.
- Zoom in/out.
- Selectable architecture nodes.
- Expandable component details.
- Expandable database/table cards.
- Display available columns and relationships.
- Separate views for Plans A, B and C.
- Clearly distinguish existing services from proposed services.

Do not invent live database columns or claim proposed features already exist.

## 8. Required audit findings

Produce a status report covering:

- Repository review.
- Frontend integration review.
- Backend API integration review.
- Model artifact and runtime inference.
- Rule_v4 integration.
- Training data and feedback loop.
- Database schema verification.
- Cart/order/product action capabilities.
- Recommendation service contract.
- Deployment and environment configuration.
- Security and authorization.

Previously identified issues to revalidate include:

- Assistant-Service may load the model without using it for runtime inference.
- Cart action handling may contain placeholders.
- `cancel_order` may be part of training intent scope without corresponding runtime action handling.
- Events Service ORM may allow nullable `user_id`, while its API requires it.
- Recommendation Service response shape may differ from what Assistant-Service expects.
- Website ML pipeline may declare `PRODUCT_DB_URL` without using it in its execution path.
- Two website ML pipeline workflows may overlap.

Recheck these findings against the current code before treating them as confirmed.

## 9. Strict working rules

1. Start with read-only inspection.
2. Check existing databases before proposing schema changes.
3. Do not modify source code.
4. Do not create database tables or migrations.
5. Do not commit, merge or deploy anything.
6. Do not expose secrets or environment-variable values.
7. Clearly distinguish verified facts from assumptions and recommendations.
8. Do not replace working functionality without a migration plan.
9. Preserve the existing microservice architecture.
10. Implement changes only after I explicitly approve the reviewed proposal.

## 10. Expected outcome

Give me:

1. Current architecture assessment.
2. Verified model artifact vs runtime inference assessment.
3. Three architecture plans.
4. New AI-powered tool/action feature proposal.
5. Database-first findings.
6. Interactive 3D architecture explorer.
7. Prioritized implementation roadmap.
8. Exact repository and feature-branch mapping for future changes.
9. Testing and deployment plan.

We will proceed slowly, one feature at a time.

First inspect and explain. Then propose. Wait for my approval before implementation.

Our long-term goal is to evolve the existing ecommerce chatbot into a context-aware, ML-powered, tool-using AI assistant, followed by RAG, AI Agents, Agentic AI and n8n integration.
