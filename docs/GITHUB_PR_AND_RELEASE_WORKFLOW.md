🚀 GitHub Development, Pull Request & Release Workflow
Branch → Develop → Commit → Validate → Review → Merge → Release → Cleanup

Document Type: Development & Repository Workflow
Scope: Git Branching, Pull Requests, CI/CD, Merging & Release Management
Status: Active

📋 1. Overview

This document establishes a standardized GitHub workflow for managing feature branches, incremental commits, Draft Pull Requests (PRs), automated CI validation, code reviews, controlled merging, release tagging, and branch cleanup.

The primary objective is to ensure that all changes are developed independently, validated thoroughly, and approved before integration into the main branch.

The workflow also establishes consistent branch naming conventions and commit message prefixes to maintain a clean, traceable development history.

📊 2. Current Repository Status

Both existing Pull Requests are currently maintained in Draft status.

Activity	Current Status
📝 Pull Requests	🟡 Draft
🔀 Changes merged into main	❌ None
🚀 Production deployments	❌ None
🗄️ Production database migrations	❌ None
🏷️ Release tags created	❌ None
🛠️ Development and validation	🔄 Ongoing

Current state: Nothing has been merged, deployed, migrated against production, or tagged.

🌿 3. Git Branch Naming Conventions

Use consistent prefixes to identify the purpose of each branch.

Prefix	Purpose	Example
feat/	New functionality or features	feat/user-authentication
fix/	Bug fixes	fix/login-validation
docs/	Documentation changes	docs/api-guidelines
chore/	Maintenance and housekeeping	chore/dependency-cleanup
refactor/	Code restructuring	refactor/auth-service
test/	Test-related changes	test/auth-coverage
ci/	CI/CD configuration	ci/github-actions
build/	Build system and tooling changes	build/dependency-updates
perf/	Performance improvements	perf/database-queries
style/	Code style changes without logic changes	style/formatting-cleanup
3.1. Branch Naming Rules
Use lowercase letters.
Separate words using hyphens.
Always include an appropriate prefix.
Keep branch names descriptive and concise.
Avoid spaces and unnecessary special characters.
Create a separate branch for each independent task.
3.2. Recommended Branch for This Workflow
text
docs/github-pr-merge-release-workflow


This branch is appropriate because the changes introduce GitHub workflow documentation rather than application functionality.

📝 4. Commit Message Conventions

Follow a consistent commit message structure:

text
<type>: <short description>


Examples:

Prefix	Example Commit
feat:	feat: add user authentication
fix:	fix: resolve login validation issue
docs:	docs: add GitHub PR workflow
chore:	chore: update repository maintenance tasks
refactor:	refactor: simplify authentication service
test:	test: add authentication coverage
ci:	ci: configure GitHub Actions workflow
build:	build: update project dependencies
perf:	perf: optimize database queries
style:	style: format application code

Rule: Use the prefix that best describes the actual changes being committed.

🔄 5. Development & Pull Request Workflow
5.1. Create a Feature Branch

Create a dedicated branch from the latest main branch.

bash
git checkout main
git pull origin main
git checkout -b feat/user-authentication

5.2. Create a Draft Pull Request

Create a Draft PR targeting main.

During implementation:

Maintain the PR in Draft status.
Keep all changes isolated in the feature branch.
Use the same PR for subsequent commits.
Do not merge incomplete or unverified changes.
5.3. Incremental Commits & Pushes

Continue implementation within the existing branch.

bash
git add .
git commit -m "feat: implement user authentication"
git push origin feat/user-authentication


Every subsequent push automatically updates the existing PR with the latest commits.

Expected behavior:

🔄 Existing Draft PRs receive new commits.
🌿 Changes remain isolated in their respective branches.
⚙️ Configured CI workflows execute on relevant pushes.
📝 PRs remain in Draft status during implementation.
🚫 Duplicate PRs are not created for subsequent commits.
5.4. Continuous Integration & Validation

Run the configured automated CI checks whenever new commits are pushed.

Validation	Expected Result
🧪 Unit Tests	Passing
🔗 Integration Tests	Passing
🏗️ Build Verification	Successful
🧹 Linting & Formatting	Passing
🔎 Type Checking	Passing
🔐 Security Checks	Passing, where configured
⚙️ CI Workflows	Green

If any check fails, resolve the issue, commit the fix, and push the updated changes to the same branch.

The PR must remain in Draft status throughout implementation and initial validation.

5.5. Final Review & Readiness

Before marking a PR as Ready for Review, verify:

Implementation is complete.
All intended changes are included.
Required CI checks are green.
Automated tests are passing.
Build verification is successful.
Final code diff has been reviewed.
Outstanding review comments are resolved.
No unintended changes remain.

Once all conditions are satisfied, mark the Draft PR as Ready for Review.

5.6. Approval & Squash Merge

After the PR is ready:

Obtain all required code review approvals.
Verify all required CI checks are green.
Confirm repository branch protection requirements are satisfied.
Squash all PR commits into a single commit.
Merge the PR into main.
Verify the resulting commit on main.

Never bypass required reviews or repository protection rules.

🏷️ 6. Release & Tagging Workflow

Release tagging must happen only after the appropriate changes have been merged and the release has been approved.

Follow semantic versioning where applicable:

text
vMAJOR.MINOR.PATCH


Examples:

Version	Meaning
v1.0.0	Major release
v1.1.0	Minor release
v1.1.1	Patch release

Example commands:

bash
git checkout main
git pull origin main

git tag -a v1.1.0 -m "Release v1.1.0"
git push origin v1.1.0


Release tags must reference the intended release commit on main.

Important: Do not create release tags during Draft PR development or before the release approval process.

🧹 7. Feature Branch Cleanup

After a Pull Request has been successfully merged, its feature branch can be deleted.

7.1. Cleanup Rules
Branch	Cleanup Action
Merged feature branch	🗑️ Delete
Unmerged feature branch	🔒 Retain
Active development branch	🔒 Retain
main branch	♾️ Keep permanently
Release tags	📌 Retain according to policy
7.2. Delete a Merged Local Branch
bash
git checkout main
git pull origin main

git branch -d feat/user-authentication

7.3. Delete a Merged Remote Branch
bash
git push origin --delete feat/user-authentication


GitHub can also automatically delete merged head branches when the repository's automatic branch deletion setting is enabled.

Important: Never delete unmerged branches that contain work still required by the project.

🔀 8. Complete Development-to-Release Flowchart
mermaid
flowchart TD
    A(["🌿 Create Feature Branch"]) --> B["📝 Create Draft PR"]
    B --> C["💻 Implement Changes"]
    C --> D["📤 Commit & Push"]
    D --> E["🔄 Update Existing Draft PR"]
    E --> F["⚙️ Execute CI Checks"]

    F --> G{"✅ All Required Checks Green?"}
    G -- No --> H["🔧 Fix Issues"]
    H --> D

    G -- Yes --> I["🔍 Complete Final Review"]
    I --> J{"📋 Implementation Complete?"}

    J -- No --> C
    J -- Yes --> K["🟢 Mark Ready for Review"]

    K --> L["👥 Obtain Required Approvals"]
    L --> M{"🔐 Approval & Branch Rules Satisfied?"}

    M -- No --> L
    M -- Yes --> N["🎯 Squash & Merge into main"]

    N --> O["🏷️ Approved Release & Tagging"]
    O --> P["🚀 Deployment Process"]
    P --> Q["🧹 Delete Merged Feature Branch"]

    Q --> R(["🏁 Workflow Complete"])

    style A fill:#dbeafe,stroke:#2563eb,color:#1e3a8a
    style K fill:#dcfce7,stroke:#16a34a,color:#14532d
    style N fill:#dbeafe,stroke:#2563eb,color:#1e3a8a
    style O fill:#ede9fe,stroke:#7c3aed,color:#4c1d95
    style R fill:#dcfce7,stroke:#16a34a,color:#14532d

🛡️ 9. Repository Protection Rules

Until a Pull Request is approved and merged, the following restrictions apply:

Operation	Draft Development
📤 Incremental commits	✅ Allowed
🔄 Push updates to existing branches	✅ Allowed
📝 Update existing Draft PRs	✅ Allowed
⚙️ Automated CI execution	✅ Allowed
🔍 Code review and validation	✅ Allowed
🔀 Merge into main	❌ Not allowed
🚀 Production deployment	❌ Not authorized
🗄️ Production database migrations	❌ Not authorized
🏷️ Release tagging	❌ Not authorized
🧹 Delete active feature branches	❌ Not allowed

Required reviews, CI requirements, and repository branch protection rules must never be bypassed.

📌 10. Expected Outcome

The development workflow must maintain the following guarantees:

Both existing PRs remain isolated from main during development.
New commits automatically update their respective Draft PRs.
CI validation runs according to repository configuration.
Failed checks are resolved before review readiness.
PRs are marked Ready for Review only after implementation is complete.
Required approvals are obtained before merging.
Changes are integrated using Squash and Merge.
Release tags are created only through the approved release process.
Merged feature branches are cleaned up after successful integration.
⭐ 11. Core Workflow Principles
text
🌿 BRANCH
   ↓
💻 DEVELOP
   ↓
📤 COMMIT & PUSH
   ↓
📝 DRAFT PR
   ↓
⚙️ CI VALIDATION
   ↓
🔍 CODE REVIEW
   ↓
✅ APPROVAL
   ↓
🎯 SQUASH & MERGE
   ↓
🏷️ RELEASE TAG
   ↓
🚀 DEPLOY
   ↓
🧹 BRANCH CLEANUP


Non-negotiable principles:

🔒 Keep main protected.
📝 Keep incomplete PRs in Draft status.
🔄 Validate every meaningful update.
✅ Require green CI checks and required approvals.
🚫 Prevent premature production changes.
🏷️ Tag only approved releases.
🧹 Remove merged feature branches.
📦 Maintain a clean and traceable Git history.

Final Objective: Establish a predictable, transparent, and controlled GitHub development lifecycle with incremental implementation, continuous validation, safe merging, structured releases, and disciplined branch management.
