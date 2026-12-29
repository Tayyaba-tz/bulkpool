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

`cd backend && pytest -q`. To use PostgreSQL set `TEST_DATABASE_URL` to an **empty** database whose
name contains `bulkpool` (all its rows are deleted). Never point it at your Neon data.
Browser tests are in `tests/`.

## Where the build differs from the technology list

- SQLAlchemy runs synchronously with psycopg (not async with asyncpg).
- No PostGIS, GeoAlchemy2 or pg_trgm: distance and text similarity are computed in Python.
- A database-backed rate limiter is used instead of slowapi.
- The frontend uses plain scripts rather than ES modules.
- Sign-in uses a bearer token kept by the browser, not an httpOnly cookie.
- ARQ/Celery with Redis is listed as "later" and is not included.
