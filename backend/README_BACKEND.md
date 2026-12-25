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

An existing SQLite database that already has the tables can adopt migrations without
touching its data:

```powershell
alembic stamp head
alembic check
```

## Tests

```powershell
python -m pytest -q
```

Tests run against an isolated temporary SQLite database created from the Alembic
migrations, so your local `bulkpool.db` is never touched.

## Implemented local MVP (behavior verified by tests)
- Signup/login with Argon2 password hashing and JWT bearer tokens
- GET/PATCH/DELETE `/me` (deactivation only)
- Create/list/get/edit pools, join/update membership and leave before MOQ
- Server-side MOQ status and order listing
- Supplier quote tiers and landed unit-price estimate
- Conversations, member checks, messages, read position and WebSocket broadcast

## Known gaps (not disguised as complete)
- Frontend live-mode contract mismatches remain: multipart `POST/PATCH /pools`,
  `/me/settings` persistence, chat ID format, `/support/disputes`, unread counts,
  consent capture, quote UI, frontend WebSocket client.
- SQLite is the local default. Set `DATABASE_URL` (and install the matching driver)
  for PostgreSQL/TiDB before deployment.
- Email OTP, password reset, phone OTP, account export, secure file uploads,
  persistent refresh/revocation, login lockouts and robust WebSocket authentication
  are not implemented; these endpoints return explicit 501 responses.
- Concurrency-safe joins (`SELECT ... FOR UPDATE`) and database migrations for
  future schema changes are next steps.
- This is a development MVP, not production-ready. Never commit `.env`, database
  files, or secrets.
