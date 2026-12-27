# BulkPool

Group-buying app: people pool demand until a supplier's minimum order quantity (MOQ) is reached.

- Frontend: vanilla HTML, CSS and JavaScript in this folder (no build step).
- Backend: FastAPI, SQLAlchemy and Alembic in `backend/`.

## Run locally (Python 3.12+)

Terminal 1, backend:

    cd backend
    python -m venv .venv
    source .venv/bin/activate          # Windows: .venv\Scripts\activate
    pip install -r requirements-dev.txt
    cp .env.example .env               # set SECRET_KEY (32+ random characters)
    alembic upgrade head
    uvicorn main:app --reload --no-access-log

Terminal 2, frontend (from the project root):

    python -m http.server 5500

Open http://localhost:5500. On port 5500 the frontend uses the local backend automatically.
On any other port it runs without a server (browse sample pools or use the local demo).

API docs: http://127.0.0.1:8000/docs. Health check: http://127.0.0.1:8000/health.

The default database is SQLite. For PostgreSQL set `DATABASE_URL=postgresql://...` in `.env`.
If you have an old `bulkpool.db` with tables but no migration history, run
`alembic stamp 0001_initial` before `alembic upgrade head` (back the file up first).

## Tests

    cd backend && pytest -q

To run them on PostgreSQL, set `TEST_DATABASE_URL` to an empty database whose name contains
`bulkpool`. The tests delete all its rows.

Browser tests need `pip install playwright && playwright install chromium`.
With `python -m http.server 8765` running in the project root:

    python tests/e2e_demo_mode.py
    python tests/e2e_guest_and_auth.py
    python tests/e2e_live_mode_mocked.py

With the backend on a throwaway database and the frontend on port 5500:

    python tests/e2e_live_real_backend.py

## Deploy

The frontend deploys from the project root (`.vercelignore` leaves out the backend).
The backend needs its own Python or Docker host (`backend/Dockerfile`). After deploying it:

1. Set `apiBase` in `js/config.js` to its HTTPS URL.
2. Set `CORS_ORIGINS` on the backend to the frontend's URL.
3. Set `SECRET_KEY` and `DATABASE_URL` on the host.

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

Unfinished uploads are cleared by the daily cleanup job.

## Weekly backups

Add the repository secrets `DATABASE_URL` (direct, non-pooled) and `BACKUP_PASSPHRASE`.
The schedule runs only from the default branch. The backup covers the database, not uploaded files.

    gpg --output backup.dump --decrypt backup.dump.gpg
    pg_restore --no-owner --dbname "$TARGET_DATABASE_URL" backup.dump   # pg_restore 18+

## Sign-in and security

Passwords use Argon2id. Sessions can be revoked, logins are rate limited, and one-time codes
and reset links expire and work once.

- Email codes and password reset need `EMAIL_PROVIDER=resend` (with `RESEND_API_KEY`, `EMAIL_FROM`).
  For local testing set `EMAIL_PROVIDER=local`: messages are written to `backend/.local_outbox/`
  and nothing is sent. With `none` (the default) these features report that email is not set up.
- Set `FRONTEND_URL` to the frontend's address; reset links point there.
- Phone verification needs `SMS_PROVIDER=twilio` and the `TWILIO_*` values.
- In production set `APP_ENV=production`, and `TRUST_PROXY_HEADERS=true` only behind a proxy you trust.
- After upgrading an existing database, everyone has to log in again.

## Live chat

The open conversation uses `/ws/conversations/{id}`. Unread badges refresh every few seconds, which also
covers for the socket if it drops. A proxy in front of the API must allow WebSockets.

## Background tasks

Jobs are kept in the `jobs` table (PostgreSQL: `FOR UPDATE SKIP LOCKED` and `LISTEN/NOTIFY`), so no
Redis is needed. Failed jobs are retried up to 5 times.

| Task | When |
|---|---|
| Pool status updates, MOQ reached and expired notices | hourly, and after a pool changes |
| Deadline reminders (2 days or less left) | hourly, once per member |
| Saved alert matching | when a pool is posted, plus an hourly sweep |
| Email summaries (opt-in in Settings) | daily after 08:00 Pakistan time |
| Cleanup of expired uploads, sessions, codes, old notifications and jobs | daily |

Run them with any of these (combining is safe):

- `BACKGROUND_WORKER=true` runs them inside the API.
- `python -m app.worker` runs a separate worker (`--once` to run due jobs and exit).
- The `scheduled-jobs.yml` workflow calls the deployed API. Set `CRON_SECRET` on the host, and the
  repository secrets `API_URL` and `CRON_SECRET`. It runs only from the default branch, and GitHub
  may delay scheduled runs.

Emails need an email provider (see Sign-in and security) and go only to verified addresses.

## Not built yet

- Permanent account deletion and data export (deleting only deactivates the account).
- Live pool-progress updates on screen (chat is live; pool numbers refresh on reload).
- Platform: content moderation, a counters endpoint, account activation and completed-order events.
