# BulkPool backend

## Setup (Windows PowerShell)

From the `backend` directory, with `.venv` activated:

```powershell
python -m pip install -r requirements.txt
Copy-Item .env.example .env
# Edit .env and set SECRET_KEY to a long random value:
#   python -c "import secrets; print(secrets.token_urlsafe(48))"
alembic upgrade head
python -m uvicorn main:app --reload
```

Open http://127.0.0.1:8000/docs and http://127.0.0.1:8000/health.

`SECRET_KEY` has **no default** — the app refuses to start without it. All configuration
(`DATABASE_URL`, `SECRET_KEY`, `ACCESS_TOKEN_MINUTES`, `CORS_ORIGINS`) is read from
environment variables / the git-ignored `.env`. SQLite (`sqlite:///./bulkpool.db`) is
the local default; set `DATABASE_URL` to PostgreSQL or TiDB for deployment.

### Existing local database

An existing SQLite database that already has the original 8 tables can adopt migrations
without touching its data:

```powershell
alembic stamp 0001_initial   # only if not already stamped
alembic upgrade head         # applies 0002_pool_details
alembic check
```

### Pool API contract (live frontend)

`POST /pools` and `PATCH /pools/{id}` accept `multipart/form-data` with:
- `data`: JSON string of pool fields (`name`, `description`, `subtitle`, `link`, `cat`,
  `qty`, `moqRange`, `goal`, `tiers`, `locationLabel`, `city`, `lat`, `lng`,
  `deadlineDate`, `tracking`); JSON request bodies also remain supported.
- `files`: 0–8 uploads (`MAX_UPLOAD_MB=20` each; allowed extensions and other limits
  are in `.env.example`). Validated by extension, size and content signature, stored
  under randomized names in `UPLOAD_DIR`, downloadable only by pool owner/members via
  `GET /pools/{id}/attachments/{attachment_id}`. A thumbnail data URI is generated
  from the first uploaded image.

`PATCH` updates pool fields, tiers and (when provided) attachments; it never changes
membership totals because the frontend edit form submits total pool quantity.

## Tests

```powershell
python -m pytest -q
```

Tests run against an isolated temporary SQLite database created from the Alembic
migrations, so your local `bulkpool.db` is never touched.

## Implemented local MVP (behavior verified by 18 pytest tests)
- Signup/login with Argon2 password hashing and JWT bearer tokens
- GET/PATCH/DELETE `/me` (deactivation only)
- Multipart `POST/PATCH /pools` matching the frontend form, including persisted
  `link`, `tiers`, `moqRange`, `tracking`, attachment metadata and image thumbnails
- Join/update membership, leave before MOQ, server-side status, order listing
- Supplier quote tiers and landed unit-price estimate
- Conversations, member checks, messages, read position and WebSocket broadcast

## Known gaps (not disguised as complete)
- Frontend live-mode contract mismatches still open: `/me/settings` persistence,
  `PATCH /me` email/avatar, chat ID format and unread counts, `POST /support/disputes`,
  consent sent from UI, quote UI, frontend WebSocket client, `Expired` in frontend.
- SQLite is the local default. Set `DATABASE_URL` (and install the matching driver)
  for PostgreSQL/TiDB before deployment. Uploads use local disk (use S3/R2 in production).
- Email OTP, password reset, phone OTP, account export, persistent refresh/revocation
  and login lockouts are not implemented; these endpoints return explicit 501 responses.
- Concurrency-safe joins (`SELECT ... FOR UPDATE`) are planned for Step 4.
- This is a development MVP, not production-ready. Never commit `.env`, database
  files, uploads, or secrets.
