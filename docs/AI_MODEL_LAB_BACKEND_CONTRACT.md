# AI Model Lab — Assistant-Service Backend Contract

**Status:** Proposed contract only. No routes, models, migrations, storage adapters or workers are implemented by this document.

## Responsibility
Assistant-Service is the planned owner of the authenticated ML Lab workflow: project/session metadata, ownership checks, upload coordination, training-job state, evaluation summaries and prediction requests.

The existing ecommerce chatbot and its text-intent model remain separate. Do not replace, rename or mix the existing intent artifact with an image classifier.

## Identity and authorization
- Accept only the existing verified authentication mechanism.
- Derive owner ID from verified JWT/session claims or a trusted auth-profile validation flow.
- Never trust user_id, owner IDs or storage paths supplied by the browser.
- Check ownership on every project, class, image, training run, artifact and prediction operation.
- Return non-disclosing not-found/forbidden responses to prevent resource enumeration.

## Proposed resource lifecycle
authenticated user -> temporary session -> project -> classes -> image records -> training run -> private model artifact -> predictions

A project in temporary mode belongs to one temporary session. It must not survive logout unless a separately approved saved-project retention mode is introduced.

## Candidate API surface (not implemented)
| Method | Candidate route | Purpose |
|---|---|---|
| POST | /api/ml/sessions | Start a temporary ML Lab session |
| GET | /api/ml/sessions/current | Read current session |
| DELETE | /api/ml/sessions/current | End session and request cleanup |
| POST | /api/ml/projects | Create project |
| GET | /api/ml/projects | List projects in current session |
| GET | /api/ml/projects/{project_id} | Read an owned project |
| DELETE | /api/ml/projects/{project_id} | Delete an owned temporary project |
| POST | /api/ml/projects/{project_id}/classes | Create a dynamic class |
| PATCH | /api/ml/classes/{class_id} | Rename an owned class |
| DELETE | /api/ml/classes/{class_id} | Delete an owned class |
| POST | /api/ml/projects/{project_id}/images | Upload validated images |
| GET | /api/ml/projects/{project_id}/images | List owned image metadata |
| DELETE | /api/ml/images/{image_id} | Delete an owned image |
| POST | /api/ml/projects/{project_id}/training-runs | Queue training |
| GET | /api/ml/training-runs/{run_id} | Read status and evaluation |
| POST | /api/ml/training-runs/{run_id}/predictions | Predict an unseen image |
| POST | /api/ml/predictions/{prediction_id}/feedback | Submit optional actual label |

Route names are illustrative. Confirm existing Flask routing conventions before implementation.

## Temporary storage and cleanup
Training requires server-side access to image bytes. Use private object storage with opaque generated keys, never a public bucket or repository folder. Keep scratch datasets and checkpoints on isolated worker scratch storage. Persist only minimum metadata required for the temporary session.

Logout should mark the session cleanup-pending, prevent new work, cancel or safely stop jobs where possible, delete image objects/derived images/checkpoints/model artifacts, remove or expire session metadata, verify deletion, and retry failures idempotently. Run expiry cleanup for abandoned sessions. Browser closing is not a reliable logout signal; TTL cleanup is mandatory as a fallback.

## Data model discussion (not a migration)
Potential entities include temporary sessions, projects, classes, image metadata, training runs and prediction/feedback records. This is a logical model only. Inspect live database schemas, current SQLAlchemy models, Alembic history, key types and provider boundaries before deciding whether new tables are needed.

Store object keys and metadata in the database; do not store large image/model binaries in ordinary relational columns by default. Avoid cross-database foreign keys to Auth Service; store a verified external owner identifier if databases are separate.

## Training and model boundaries
The image-training implementation must be isolated from the current NLP intent model. Model architecture (for example, transfer learning) and worker/queue selection must be decided after dependency, memory, CPU, timeout and deployment review. Training progress must represent actual job state, not a fabricated percentage.

## Required tests before enabling endpoints
- Unauthenticated requests are rejected.
- User A cannot read, mutate, predict with or delete User B's resources.
- Client-supplied owner IDs are ignored.
- Invalid, oversized, corrupt and unsupported images are rejected.
- Class and upload quotas are enforced server-side.
- Duplicate cleanup requests are safe and idempotent.
- Storage deletion failure remains pending and is retried.
- Expired sessions are cleaned even without browser logout.
- Existing chatbot routes, auth behaviour and text-model loading pass regression tests.
