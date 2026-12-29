# BulkPool

Group buying: people pool demand until a supplier's minimum order quantity (MOQ) is reached.
Frontend: HTML, CSS and JavaScript (this folder). Backend: FastAPI in `backend/`.

## Run locally (Python 3.12+)

    cd backend
    python -m venv .venv
    .venv\Scripts\activate            # macOS/Linux: source .venv/bin/activate
    pip install -r requirements-dev.txt
    copy .env.example .env            # macOS/Linux: cp .env.example .env   (then fill it in)
    alembic upgrade head              # creates or updates the tables
    uvicorn main:app --reload --no-access-log

In a second terminal, from the project root: `python -m http.server 5500`, then open
http://127.0.0.1:5500. API docs: http://127.0.0.1:8000/docs.

## Database (Neon)

Use the connection string from Neon's Connect dialog with pooling off (instant job pickup needs a
direct connection). This is not a Neon "API key". `alembic upgrade head` creates every table.
Data in an older local SQLite file is not copied.

## WhatsApp verification

1. In Meta for Developers create an app, add WhatsApp, and note the phone number ID.
2. In WhatsApp Manager create an **Authentication** template with a **Copy code** button and get it approved.
3. Use a permanent (system user) access token; the dashboard's test token expires within a day.
4. With Meta's test number you can only message recipients you have added to its allowed list.

Users save a phone number (`+92...` or `03...`) and verify it on the Verification page.

## Background jobs

One queue in the database handles milestone alerts (80%, 95%), deadline alerts (48h, 24h, 2h), quote
alerts, saved-search matches, recurring orders, email digests and cleanup. `BACKGROUND_WORKER=true`
runs it inside the API; or run `python -m app.worker`; or deploy and set `CRON_SECRET` on the host plus
the repository secrets `API_URL` and `CRON_SECRET` for `.github/workflows/scheduled-jobs.yml`.

## Deploy

The frontend deploys from the root (`.vercelignore` excludes the backend). Host the backend with
`backend/Dockerfile`, set `apiBase` in `js/config.js` to its HTTPS URL, and set `CORS_ORIGINS`,
`FRONTEND_URL` and `PUBLIC_API_URL`. Local file storage is lost on hosts without a persistent disk;
use S3-compatible storage there. Weekly encrypted backups need the repository secrets
`DATABASE_URL` and `BACKUP_PASSPHRASE`.

## Tests

By default uploaded files are on the server's disk and are lost on hosts without persistent storage.
Use object storage in production (see File uploads).

## File uploads

1. `POST /uploads` `{filename, size}` checks the type, size and the user's quota, and returns a signed link.
2. The browser sends the file to that link with `PUT`.
3. `POST /uploads/{id}/complete` checks the real content. Large photos are resized and EXIF data is removed.
4. The pool is saved with `uploadIds`. Members download through `GET /pools/{id}/attachments/{id}/link`.

The older multipart `files` field still works and follows the same checks.

Each user gets `USER_STORAGE_LIMIT_MB` (200). To change one user's limit:

    UPDATE users SET storage_limit_mb = 500 WHERE email = 'someone@example.com';

For S3, Cloudflare R2 or Supabase Storage, set the `S3_*`, AWS key and `STORAGE_BACKEND=s3`
values from `backend/.env.example`. On the bucket (keep it private):

- Allow CORS `PUT` from the frontend's address, with the `Content-Type` header.
- Add a lifecycle rule that deletes objects under `staging/` after one day.

Unfinished uploads are cleared when that user next uploads; a scheduled cleanup belongs to Background Tasks.

## Where the build differs from the technology list

Add the repository secrets `DATABASE_URL` (direct, non-pooled) and `BACKUP_PASSPHRASE`.
The schedule runs only from the default branch. The backup covers the database, not uploaded files.

    gpg --output backup.dump --decrypt backup.dump.gpg
    pg_restore --no-owner --dbname "$TARGET_DATABASE_URL" backup.dump   # pg_restore 18+

## Not built yet

- Email and phone one-time codes and password reset (the API answers 501).
- Permanent account deletion and data export (deleting only deactivates the account).
- Login rate limits.
- Background jobs: reminders, status updates, email summaries, cleanup, saved alerts.
- Platform: content moderation, a counters endpoint, account activation and completed-order events.
- Live chat updates in the frontend (messages load when a chat is opened).
