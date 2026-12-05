# AI Model Lab private storage configuration

AI Model Lab stores normalized dataset images, thumbnails, and trained model artifacts
in the private Supabase Storage bucket named `ai-model-lab`.

## Render environment variables

Configure these on the **Assistant-Service backend web service** in Render:

| Variable | Value |
| --- | --- |
| `SUPABASE_URL` | The project URL from Supabase Project Settings → API |
| `SUPABASE_SERVICE_ROLE_KEY` | The server-side service-role key from Supabase Project Settings → API Keys |
| `ML_LAB_STORAGE_BUCKET` | `ai-model-lab` |

Do not add the service-role key to Angular, browser configuration, GitHub source,
workflow logs, screenshots, or API responses. Do not paste it into ChatGPT.
Set it directly in Render's secret environment-variable editor.

## Bucket security

- Keep the `ai-model-lab` bucket private (Public bucket OFF).
- Do not create public read policies.
- The backend uses the service-role key and performs user/project ownership checks
  before returning any file.
- Browser clients must use authenticated Assistant-Service endpoints, not public
  object URLs.

## Object layout

```text
users/{user_id}/projects/{project_id}/
  images/{image_id}.jpg
  thumbnails/{image_id}.jpg
  models/run-{training_run_id}-attempt-{attempt_number}.joblib
```

Object keys are stored in the database. The bucket is private, and no service-role
credential or signed storage URL is returned by the API.

## Deletion consistency

Database deletion and private-object cleanup are coordinated through the
`ml_lab_storage_deletions` table:

- The project/class/image metadata deletion and cleanup request are committed in
  one database transaction.
- Private Storage objects are deleted only after that transaction commits.
- If Storage is unavailable, the cleanup row remains `pending` and records
  its attempt count and last error.
- Pending cleanup is retried when the authenticated workspace or project list is
  loaded. The API returns HTTP 202 and `storage_cleanup: pending` when the
  metadata is deleted but object cleanup still needs retrying.
- A scheduled worker/cron retry can be added later for guaranteed background
  cleanup even when the user does not revisit the workspace.

## Operational notes

- Storage calls fail closed when the backend credentials are missing.
- Existing temporary files under `/tmp/ai-model-lab` are not automatically copied.
- Configure the Render variables only after the code is reviewed and the private
  bucket's Public setting has been confirmed OFF.
- Apply the Alembic migration through the existing controlled migration workflow;
  do not run it manually in production during development.
