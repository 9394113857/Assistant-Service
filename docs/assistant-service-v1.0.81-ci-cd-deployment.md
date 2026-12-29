# Assistant-Service v1.0.81 --- Stage 3 CI, Docker Release, CD and Runtime Migration

> **Repository:** `9394113857/Assistant-Service`\
> **Release:** `v1.0.81`\
> **Release commit:** `9a6ff961565efb79bf690e889146a0edbf098f7a`\
> **Branch:** `main`\
> **Feature:** Stage 3 --- secure conversation history and guest
> ownership\
> **Deployment target:** [Assistant-Service on
> Render](https://assistant-service-g24j.onrender.com/)\
> **Release date:** 29 December 2026

This note records the actual GitHub Actions jobs and steps observed for
the v1.0.81 release, the automatic Render deployment, and the production
startup migration. It distinguishes CI-only database testing from the
migration that actually ran against the production database.

------------------------------------------------------------------------

## 1. Release outcome at a glance

  Area                                          Observed result
  --------------------------------------------- --------------------------------------------
  GitHub release tag                            `v1.0.81`
  Git commit                                    `9a6ff961565efb79bf690e889146a0edbf098f7a`
  Main-branch CI run                            `#1294` --- success
  Version-tag CI run                            `#1295` --- success
  PostgreSQL migration/worker integration job   success
  Model artifact validation job                 success
  Docker release job                            success on the version-tag run
  Automatic CD run                              success
  Render deployment                             `live`
  Runtime Alembic revision                      `20261229_0002`
  Application model                             `ml_five_intent_v1`, loaded
  Production health response                    HTTP 200

### Relevant GitHub Actions runs

-   [Main push CI --- run
    #1294](https://github.com/9394113857/Assistant-Service/actions/runs/52477375700)
-   [v1.0.81 tag CI and Docker release --- run
    #1295](https://github.com/9394113857/Assistant-Service/actions/runs/52477420141)
-   [Automatic Render CD ---
    run](https://github.com/9394113857/Assistant-Service/actions/runs/52477820360)
-   [Stage 3 PR
    #101](https://github.com/9394113857/Assistant-Service/pull/101)

------------------------------------------------------------------------

## 2. End-to-end release flow

The release used two CI executions for the same commit, followed by one
automatic CD execution.

``` mermaid
flowchart TD
    A["Stage 3 PR #101 merged into main"] --> B["Commit 9a6ff961..."]
    B --> C["Push to main"]
    B --> D["Create/push tag v1.0.81"]

    C --> E["CI run #1294"]
    E --> F["CI validation: PASS"]
    E --> G["PostgreSQL integration: PASS"]
    E --> H["Model validation: PASS"]
    E --> I["Docker Release: SKIPPED"]

    D --> J["CI run #1295"]
    J --> K["CI validation: PASS"]
    J --> L["PostgreSQL integration: PASS"]
    J --> M["Model validation: PASS"]
    K --> N["Immutable tag validation: PASS"]
    L --> O["Docker Release: PASS"]
    M --> O
    N --> O

    O --> P["Publish assistant-service:v1.0.81"]
    P --> Q["Capture immutable SHA-256 image digest"]
    Q --> R["Upload release image manifest artifact"]
    R --> S["workflow_run triggers CD"]
    S --> T["CD verifies CI + model + Docker jobs"]
    T --> U["Verify tag SHA equals current main HEAD"]
    U --> V["Download and verify image digest manifest"]
    V --> W["Call Render Deploy API with exact image digest"]
    W --> X["Poll the exact Render deployment"]
    X --> Y["Wait 30 seconds for app startup"]
    Y --> Z["HTTP 200 + commit + model + SHA verification"]
    Z --> AA["Deployment successful"]
    AA --> AB["Application startup runs Alembic upgrade"]
    AB --> AC["Production DB revision: 20261229_0002"]
```

**Important:** A successful push-to-main CI run is not itself a Docker
release and does not deploy to Render. The version-tag run is the
release-producing run. The CD workflow proceeds only after the
successful version-tag CI/Docker release.

------------------------------------------------------------------------

## 3. CI workflow --- triggers and jobs

**Workflow file:** `.github/workflows/ci-render.yml`\
**Workflow name:** `🚀 CI - Backend Assistant Service Render`

### Triggers configured in the workflow

-   Push to any branch.
-   Push of a version tag matching `v*`.
-   Pull request targeting any branch.
-   Manual `workflow_dispatch`.

For this release, the observed executions were:

  --------------------------------------------------------------------------
  Run            Ref            Event          Purpose        Result
  -------------- -------------- -------------- -------------- --------------
  #1294          `main`         `push`         Validate the   success
                                               merged commit  
                                               on main        

  #1295          `v1.0.81`      `push`         Validate the   success
                                               release tag    
                                               and produce    
                                               the Docker     
                                               release        
  --------------------------------------------------------------------------

Both runs tested the same commit SHA. The Docker release job was skipped
in #1294 because it was a branch push. It ran successfully in #1295
because that run was triggered by the version tag.

### CI job dependency overview

``` mermaid
flowchart TD
    A["CI workflow starts"] --> B["Assistant Service CI"]
    B --> C["PostgreSQL Migration and Worker Integration"]
    B --> D["Model Artifact Validation"]
    C --> E["Docker Release gate"]
    D --> E
    E --> F{"Ref is a v* tag?"}
    F -->|No: main push| G["Docker job skipped"]
    F -->|Yes: v1.0.81| H["Build and publish versioned image"]
    B --> I["Auto-merge model-only PR job"]
    C --> I
    D --> I
    I --> J["Skipped for this Stage 3 release"]
```

The workflow defines these jobs:

1.  `ci` --- **Assistant Service CI**
2.  `postgres-integration` --- **PostgreSQL Migration and Worker
    Integration**
3.  `model-artifact-validation` --- **Model Artifact Validation**
4.  `docker-release` --- **Docker Release**, only for version tags after
    required checks pass
5.  `auto-merge-model-pr` --- **Auto-Merge Verified Model-Only PR**,
    only for eligible model-promotion PRs

------------------------------------------------------------------------

## 4. CI job 1 --- Assistant Service CI

**Actual result:** success in both run #1294 and run #1295.

The job starts an isolated PostgreSQL 17 service container and uses
Python 3.11.

### Steps executed

  -----------------------------------------------------------------------------------------------
                         Order GitHub Actions step   What it does
  ---------------------------- --------------------- --------------------------------------------
                             1 Set up job /          Prepare the Ubuntu runner and PostgreSQL
                               Initialize containers service container.

                             2 📦 Checkout           Check out the exact source revision, with
                               Repository            full Git history available.

                             3 🧾 Validate all       Parse every `.github/workflows/*.yml` file
                               GitHub Actions        to catch invalid workflow YAML.
                               workflow YAML files   

                             4 🐍 Setup Python       Install Python 3.11 and configure pip
                                                     caching.

                             5 📚 Install            Upgrade pip and install `requirements.txt`.
                               Dependencies          

                             6 📁 Verify Project     Confirm `requirements.txt`, `Dockerfile`,
                               Structure             `run.py`, and `wsgi.py` exist.

                             7 🔍 Validate Python    Parse repository Python files with Python
                               Syntax                AST; report syntax/encoding/read errors.

                             8 🗄️ Upgrade isolated   Upgrade a temporary PostgreSQL database from
                               PostgreSQL schema     revision `20261228_0001` to migration head
                                                     and verify the Stage 3 schema/backfill.

                             9 🧪 Run Unit Tests     Run
                                                     `python -m unittest discover -s tests -v`.

                            10 🔒 Validate immutable On a version-tag run only, require a newly
                               release tag           created semantic-version tag and verify it
                                                     points to a commit already in main history.

                            11 ✅ CI Completed       Print the CI success summary.
                               Successfully          

                            12 Post-job cleanup      Run action post-steps, stop containers, and
                                                     finish the job.
  -----------------------------------------------------------------------------------------------

### What the isolated PostgreSQL 17 migration test verified

This is a CI test database, not the production Supabase database.

The test deliberately:

1.  Creates the application against the temporary PostgreSQL 17
    database.
2.  Upgrades the schema to the previous known revision, `20261228_0001`.
3.  Inserts representative legacy authenticated and guest chat-session
    rows.
4.  Inserts a legacy chat message for the authenticated session.
5.  Upgrades from `20261228_0001` to the current migration head.
6.  Checks the resulting history metadata and legacy backfill.
7.  Confirms that the `guest_conversation_owners` table exists.
8.  Confirms that `chat_sessions` contains the expected columns:
    -   `title`
    -   `updated_at`
    -   `archived_at`
    -   `deleted_at`
    -   `guest_owner_id`

The test also checks that the authenticated legacy session receives a
conversation identifier and a title derived from its message, while the
legacy guest row remains without a newly claimed conversation
identifier. This protects the intended legacy-guest ownership boundary.

**Result:** `PostgreSQL Alembic upgrade to head verified.`

### Tag-only validation

The `🔒 Validate immutable release tag` step ran successfully for
`v1.0.81` in run #1295. It did not run for the main push in #1294.

It checks that:

-   The tag was newly created, not moved or overwritten.
-   The tag follows the expected `vMAJOR.MINOR.PATCH` format.
-   The tag commit exists in main history.

------------------------------------------------------------------------

## 5. CI job 2 --- PostgreSQL Migration and Worker Integration

**Actual result:** success in both run #1294 and run #1295.

**Database service:** PostgreSQL 16\
**Python:** 3.11\
**CI worker setting:** `ML_LAB_TRAINING_WORKER_ENABLED=false`

This is a second, separate database test job. It is not the same as the
PostgreSQL 17 migration test inside the main CI job.

### Steps executed

  --------------------------------------------------------------------------------------------------------------------------------------------
                         Order GitHub Actions step   What it does
  ---------------------------- --------------------- -----------------------------------------------------------------------------------------
                             1 Set up job /          Prepare the runner and PostgreSQL 16 service.
                               Initialize containers 

                             2 📦 Checkout           Check out the tested commit.
                               Repository            

                             3 🐍 Setup Python       Install Python 3.11 and configure pip caching.

                             4 📚 Install            Install the application dependencies.
                               Dependencies          

                             5 🧱 Apply Complete     Run `flask --app run.py db upgrade` against the isolated PostgreSQL 16 database.
                               Alembic Migration     
                               Chain                 

                             6 🔎 Verify Alembic     Run `flask --app run.py db heads` to inspect the migration head.
                               Heads                 

                             7 🧪 Run PostgreSQL     Run
                               Worker Concurrency    `python -m unittest discover -s tests -p 'test_ml_lab_training_worker_postgres.py' -v`.
                               Tests                 

                             8 Post-job cleanup      Stop the PostgreSQL container and finish the job.
  --------------------------------------------------------------------------------------------------------------------------------------------

### Why this job exists

It checks the complete Alembic migration chain on a real PostgreSQL
service and exercises the PostgreSQL-backed worker concurrency tests. It
is a CI safety check; it does not connect to or migrate the production
Supabase database.

The `ML_LAB_TRAINING_WORKER_ENABLED=false` setting prevents the
application training worker from being started as a side effect of this
CI migration test. The tests exercise the worker-related PostgreSQL
behavior in a controlled test environment.

------------------------------------------------------------------------

## 6. CI job 3 --- Model Artifact Validation

**Actual result:** success in both run #1294 and run #1295.

### Steps executed

  ------------------------------------------------------------------------
                         Order GitHub Actions step   What it does
  ---------------------------- --------------------- ---------------------
                             1 Set up job            Prepare the runner.

                             2 📥 Checkout           Check out the release
                               Repository            source.

                             3 🔐 Verify trusted     Validate model
                               training run and      manifest provenance,
                               exact candidate       trusted ML pipeline
                               artifact              run metadata, and
                                                     SHA-256 integrity.

                             4 🐍 Setup Python       Set up Python 3.11.

                             5 📦 Install            Install project
                               Dependencies          dependencies.

                             6 🧪 Validate Model     Load the committed
                               Artifact and Manifest model using the
                                                     production model
                                                     loader and verify
                                                     that the model and
                                                     supported classes are
                                                     available.

                             7 Post-job cleanup      Finish the job.
  ------------------------------------------------------------------------

### What the provenance validation checks

When a model manifest is present, the workflow validates its model
identity, training run ID, training commit, training repository, and
expected artifact SHA-256.

It verifies that the referenced training run belongs to the trusted
`assistant-ml-pipeline` retraining workflow, ran on `main`, completed
successfully, and corresponds to the recorded training commit. For a
model-promotion PR, it also checks that the candidate artifact and
manifest match the trusted pipeline artifact.

For this release, the job completed successfully and the committed
production model passed the model-loader validation. The deployed
service later reported `ml_five_intent_v1` as loaded.

------------------------------------------------------------------------

## 7. CI job 4 --- Docker Release

**Actual result:** success in run #1295 (`v1.0.81`).\
**Main push run #1294:** skipped, as expected.

The Docker job waits for the required CI, PostgreSQL integration, and
model validation jobs. It runs only for a `v*` tag.

### Steps executed

  ------------------------------------------------------------------------
                         Order GitHub Actions step   What it does
  ---------------------------- --------------------- ---------------------
                             1 Set up job            Prepare the Docker
                                                     release runner.

                             2 📦 Checkout Tagged    Check out the exact
                               Release               `v1.0.81` tag source.

                             3 🏷️ Display Release    Print the repository,
                               Information           version, commit, and
                                                     target image name.

                             4 🧾 Generate           Generate
                               Deployment Build      `build_info.json`
                               Metadata              with version, commit,
                                                     branch, build
                                                     timestamps, model
                                                     identity/classes,
                                                     model artifact SHA,
                                                     training provenance,
                                                     and promotion
                                                     metadata.

                             5 🔐 Docker Hub Login   Authenticate to
                                                     Docker Hub using
                                                     GitHub Actions
                                                     secrets.

                             6 🔒 Verify version     If the version image
                               image tag is          already exists,
                               immutable             verify its embedded
                                                     source-commit label
                                                     rather than
                                                     overwriting another
                                                     commit's image.

                             7 🏗️ Build and publish  Build and push the
                               immutable version     versioned image if it
                               image                 is not already safely
                                                     published.

                             8 🔎 Capture exact      Pull the image,
                               image digest and      verify its
                               release provenance    source-commit label,
                                                     resolve its immutable
                                                     SHA-256 digest, and
                                                     create a release
                                                     image manifest.

                             9 📦 Archive immutable  Upload the release
                               release image         manifest as a GitHub
                               manifest              Actions artifact,
                                                     retained for 90 days.

                            10 🎉 Docker Release     Print the Docker
                               Completed             release success
                                                     summary.

                            11 Post-job cleanup      Complete Docker login
                                                     and checkout
                                                     post-steps.
  ------------------------------------------------------------------------

### Image identity and immutability

The release creates a versioned image:

``` text
docker.io/<DOCKERHUB_USERNAME>/assistant-service:v1.0.81
```

The workflow then resolves the immutable digest:

``` text
docker.io/<DOCKERHUB_USERNAME>/assistant-service@sha256:<64-character-digest>
```

The actual digest is stored in the release manifest artifact. The
deployment workflow consumes that manifest and deploys the exact digest,
rather than relying on a mutable `latest` image tag.

`build_info.json` is included in the Docker image so that the running
application can report which source commit, release, and model artifact
it contains.

------------------------------------------------------------------------

## 8. CI job 5 --- Auto-Merge Verified Model-Only PR

**Actual result for this Stage 3 release:** skipped.

This job is reserved for eligible, non-draft model-promotion pull
requests targeting `main`. It requires the model-promotion branch/title
pattern and an exact two-file change set containing only:

-   `models/assistant_intent_model.pkl`
-   `models/model_manifest.json`

It was not applicable to Stage 3 PR #101, so its skipped status is
expected. It did not block the v1.0.81 release.

------------------------------------------------------------------------

## 9. Automatic CD --- Render deployment

**Workflow file:** `.github/workflows/cd-render.yml`\
**Workflow name:** `🚀 CD - Backend Assistant Service Render`\
**Actual run:** [CD run
52477820360](https://github.com/9394113857/Assistant-Service/actions/runs/52477820360)\
**Actual result:** success

### What triggers this CD workflow

The CD workflow listens for completion of the CI workflow. Its
deployment job proceeds only when all of these are true:

-   The triggering workflow is the Assistant-Service CI workflow.
-   The CI workflow completed successfully.
-   The triggering event was a `push`.
-   The pushed ref is a version tag beginning with `v`.

The workflow then verifies that the selected tag points to the exact CI
commit and that the release's required CI, model-validation, and
Docker-release jobs all succeeded.

Branch pushes and pull requests do not deploy through this automatic
release path. Historical deployments and rollbacks are handled by the
separate controlled deployment workflow, `deploy-release.yml`.

### CD job steps actually executed

  --------------------------------------------------------------------------------
                         Order GitHub Actions step   What it does
  ---------------------------- --------------------- -----------------------------
                             1 Set up job            Prepare the deployment
                                                     runner.

                             2 🔎 Verify CI And      Verify the completed tag CI
                               Docker Release Jobs   run, semantic version tag,
                                                     tag-to-commit match, CI
                                                     success, model validation
                                                     success, and Docker release
                                                     success.

                             3 📦 Checkout Main      Check out `main` and fetch
                               Branch                tags for release
                                                     verification.

                             4 🏷️ Detect Deployment  Verify that the release tag
                               Metadata              is the current main HEAD and
                                                     read the version, commit,
                                                     model identity/classes,
                                                     artifact SHA, service URL,
                                                     and deployment timestamps.

                             5 🔎 Download and       Download the release manifest
                               verify immutable      artifact and verify the tag,
                               release image digest  commit, model identity,
                                                     artifact SHA, and image
                                                     digest.

                             6 🚀 Trigger Exact      Call the Render Deploy API
                               Versioned Image       with the exact immutable
                               Deployment            image digest and
                                                     `clearCache: do_not_clear`.

                             7 🔎 Wait For Render    Poll the exact Render
                               Deployment To Become  deployment ID until it
                               Live                  becomes `live`, or fail on a
                                                     terminal deployment
                                                     error/timeout.

                             8 ⏳ Wait For           Wait 30 seconds after Render
                               Application Startup   reports the deployment live.

                             9 ❤️ Assistant Service  Request the application root
                               Health Check          endpoint and verify HTTP 200,
                                                     exact commit, expected model
                                                     identity, expected artifact
                                                     SHA, and `model_loaded=true`.

                            10 🎉 Deployment         Print the deployment success
                               Completed             summary.
                               Successfully          

                            11 ❌ Deployment Failed  This failure-only step was
                                                     skipped because deployment
                                                     succeeded.

                            12 Post-job cleanup      Complete checkout and runner
                                                     cleanup.
  --------------------------------------------------------------------------------

### Release verification before Render is called

The CD job does not simply deploy because a workflow completed. It
checks:

1.  The CI run was a successful version-tag push.
2.  The Git tag exists and points to the CI run's exact commit.
3.  The CI validation job succeeded.
4.  The model artifact validation job succeeded.
5.  The Docker Release job succeeded.
6.  For the automatic release path, the tag commit is still the current
    `main` HEAD.
7.  The downloaded release manifest agrees with the selected version,
    commit, model, and artifact SHA.
8.  The immutable Docker digest has the expected format.

### Render deployment and post-deploy verification

The workflow sends the exact digest to Render's Deploy API. It stores
the returned deployment ID and polls that specific deployment rather
than treating API acceptance as proof of success.

After Render reports `live`, the workflow waits 30 seconds for
application startup and then checks:

-   HTTP response is `200`.
-   `.build.commit` equals the expected release commit.
-   `.build.model_id` equals the expected model identity.
-   `.build.artifact_sha256` equals the expected model artifact hash.
-   `.build.model_loaded` is `true`.

All these checks passed for v1.0.81.

------------------------------------------------------------------------

## 10. What happened inside Render after deployment

The Render deployment used the exact v1.0.81 release image. The observed
service startup sequence was:

``` mermaid
sequenceDiagram
    participant R as Render
    participant W as Assistant-Service web startup
    participant A as Alembic
    participant DB as Supabase PostgreSQL
    participant G as Gunicorn
    participant M as ML Lab worker

    R->>W: Start new application instance
    W->>A: Run serialized database migration startup
    A->>DB: Read current Alembic revision
    A->>DB: Apply pending revision 20261229_0002
    DB-->>A: Migration committed
    A-->>W: Migration startup completed
    W->>W: Load configured assistant model
    W->>G: Start web application
    W->>M: Start separate ML Lab training worker
    G-->>R: Application serves requests
    R->>G: Health check
    G-->>R: HTTP 200
```

### The migration that actually ran

The Render startup logs showed:

``` text
Assistant service starting...
Assistant service started successfully.
INFO [alembic.runtime.migration] Context impl PostgresqlImpl.
INFO [alembic.runtime.migration] Will assume transactional DDL.
INFO [alembic.runtime.migration] Running upgrade 20261228_0001 -> 20261229_0002, add conversation history metadata and guest ownership
```

The application then loaded the model and started Gunicorn. Render
health checks returned HTTP 200.

A separate read-only Supabase query confirmed the production Alembic
revision:

``` sql
SELECT version_num
FROM public.alembic_version;
```

Observed result:

``` text
20261229_0002
```

This matches the migration logged during application startup.

### Did the ML Lab training worker apply the migration?

**No.** The worker did not apply the Alembic migration.

There are two separate responsibilities:

-   **Web application startup / Alembic:** checks the database revision
    and applies committed pending migrations before the web server
    starts.
-   **AI Model Lab training worker:** handles its own background
    training work. It is not the migration runner.

The Render logs showed the old instance's ML Lab worker stopping and the
new instance's worker starting. Those worker lifecycle messages are
separate from the Alembic migration messages.

------------------------------------------------------------------------

## 11. How future SQLAlchemy model changes reach production

A SQLAlchemy model edit by itself does **not** change the production
database.

The safe path is:

``` mermaid
flowchart TD
    A["Change SQLAlchemy model"] --> B["Create Alembic migration revision"]
    B --> C["Review migration and downgrade/upgrade behavior"]
    C --> D["Commit model + migration + tests"]
    D --> E["Open feature PR"]
    E --> F["CI validates code and migration on isolated PostgreSQL"]
    F --> G{"All required checks pass?"}
    G -->|No| H["Fix and rerun CI"]
    H --> F
    G -->|Yes| I["PR reviewed and merged into main"]
    I --> J["Create a new immutable version tag"]
    J --> K["Tag CI validates and builds Docker image"]
    K --> L["Automatic CD deploys exact image digest"]
    L --> M["Render starts the application"]
    M --> N["Startup migration mechanism runs flask db upgrade"]
    N --> O["Alembic applies pending committed revisions"]
    O --> P["Web server starts and health is verified"]
```

### Important distinction

  -----------------------------------------------------------------------
  Change made                         Does production schema update
                                      automatically?
  ----------------------------------- -----------------------------------
  Edit a SQLAlchemy model only        **No**

  Create an Alembic revision but do   **No**
  not include it in the deployed      
  commit                              

  Commit the model and valid Alembic  **Yes, the startup migration
  revision, pass CI, merge, tag, and  mechanism applies pending
  deploy through this configured      revisions**
  startup path                        

  Change a model and expect Alembic   **No**
  to invent a migration automatically 
  -----------------------------------------------------------------------

For this service, the observed deployment startup path ran the migration
command before Gunicorn served traffic. Future schema changes must still
include a reviewed Alembic revision in the deployed code. CI's isolated
PostgreSQL migration checks are validation; they are not production
migrations.

The startup migration mechanism also uses serialization/advisory locking
so concurrent application starts do not independently race to apply the
same migration. The worker is kept out of the migration path.

------------------------------------------------------------------------

## 12. What v1.0.81 delivered

Stage 3 added the backend foundation for secure conversation history and
guest ownership, including:

-   Conversation history metadata on chat sessions.
-   Secure guest conversation ownership using a guest credential rather
    than trusting a conversation UUID alone.
-   Authenticated ownership tied to the verified customer identity.
-   History lifecycle operations such as rename, archive, restore, and
    soft-delete.
-   Ownership checks so one user cannot read or mutate another user's
    conversations.
-   Legacy-session handling and backfill safeguards.
-   Migration serialization before web startup.
-   PostgreSQL migration and worker-concurrency regression coverage.

The release commit is:

``` text
9a6ff961565efb79bf690e889146a0edbf098f7a
```

The production database revision verified after deployment is:

``` text
20261229_0002
```

------------------------------------------------------------------------

## 13. Source files and audit links

### Repository workflow definitions

-   [CI workflow ---
    `.github/workflows/ci-render.yml`](https://github.com/9394113857/Assistant-Service/blob/main/.github/workflows/ci-render.yml)
-   [Automatic Render CD ---
    `.github/workflows/cd-render.yml`](https://github.com/9394113857/Assistant-Service/blob/main/.github/workflows/cd-render.yml)
-   [Controlled deploy/rollback ---
    `.github/workflows/deploy-release.yml`](https://github.com/9394113857/Assistant-Service/blob/main/.github/workflows/deploy-release.yml)

### Actual run evidence

-   [Main push CI run
    #1294](https://github.com/9394113857/Assistant-Service/actions/runs/52477375700)
-   [v1.0.81 tag CI and Docker release run
    #1295](https://github.com/9394113857/Assistant-Service/actions/runs/52477420141)
-   [Automatic CD
    run](https://github.com/9394113857/Assistant-Service/actions/runs/52477820360)
-   [Stage 3 merge
    commit](https://github.com/9394113857/Assistant-Service/commit/9a6ff961565efb79bf690e889146a0edbf098f7a)
-   [Stage 3 PR
    #101](https://github.com/9394113857/Assistant-Service/pull/101)
-   [Live Assistant-Service
    endpoint](https://assistant-service-g24j.onrender.com/)

------------------------------------------------------------------------

## 14. Final operational takeaways

1.  **CI validates; it does not migrate production.** The PostgreSQL 17
    and PostgreSQL 16 databases used by CI are isolated test databases.
2.  **The version tag creates the release image.** The main push CI run
    and the version-tag CI run are separate executions, even though they
    test the same commit.
3.  **CD deploys an immutable image digest.** It verifies the release
    artifact and commit before calling Render.
4.  **Render startup applied the production migration.** The observed
    Alembic log and read-only Supabase revision query both confirmed
    `20261229_0002`.
5.  **The ML Lab worker is not the migration runner.** Worker start/stop
    logs are separate from Alembic migration execution.
6.  **Model changes do not create database migrations.** Every schema
    change still requires an explicit Alembic revision committed and
    tested with the code.
7.  **The v1.0.81 deployment passed its release checks.** CI, PostgreSQL
    integration, model validation, Docker release, automatic CD, Render
    live status, and application health verification all succeeded.

------------------------------------------------------------------------

*Documented from the Assistant-Service workflow definitions and the
recorded GitHub Actions run/job results for the v1.0.81 release on 29
December 2026. The run links above are the audit trail for the exact
execution described here.*
