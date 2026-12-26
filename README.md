# BulkPool — Demand, together

Group-buying coordination app: people post product requests with quantity, location and
deadline; related demand pools together until a supplier's minimum order quantity (MOQ)
is reached. Members review quotes together — **no payments, shipping or automatic orders**.

This branch (`integration-main-frontend`) combines the **latest team frontend from `main`**
with the **completed FastAPI backend from `backend-development`**.

## 1. Prerequisites

- Python 3.12+ (a ready virtual environment exists at `backend/.venv`)
- Git
- Internet for map tiles and address search (the map degrades gracefully offline)

## 2. First-time setup (Windows PowerShell)

```powershell
cd C:\Users\MA\bulkpool\backend
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt

# Configuration: .env already exists locally (git-ignored). For a fresh setup:
Copy-Item .env.example .env
# Edit .env and set SECRET_KEY to a long random value:
#   python -c "import secrets; print(secrets.token_urlsafe(48))"

# Apply migrations to your database:
alembic stamp 0001_initial   # only if the DB has tables but no alembic_version
alembic upgrade head
alembic check
```

`DATABASE_URL` defaults to `sqlite:///./bulkpool.db` (the file in `backend/`). The
existing `backend/bulkpool.db` is preserved and has not been modified by the integration
work; on first run apply `alembic stamp 0001_initial` then `alembic upgrade head` to bring
it to revision `0006_uploads_and_audit`. Tokens issued before migration `0004` are
intentionally rejected (sign in once again).

## 3. Run locally (two terminals)

```powershell
# Terminal 1 — backend API on port 8000
cd C:\Users\MA\bulkpool\backend
.\.venv\Scripts\Activate.ps1
python -m uvicorn main:app --reload

# Terminal 2 — frontend static server on port 5500 (from repository root)
cd C:\Users\MA\bulkpool
py -m http.server 5500
```

Open **http://localhost:5500**. On port 5500 `js/config.js` automatically sets
`apiBase = 'http://127.0.0.1:8000'` (live mode). On any other port the frontend runs in
guest/demo mode with sample data. API docs: http://127.0.0.1:8000/docs; health:
http://127.0.0.1:8000/health.

**Troubleshooting:** if port 8000 is already occupied by an older server, stop it (or run
the backend on another port and temporarily point `apiBase` in `js/config.js` to that
port). Hard-refresh (`Ctrl+F5`) after changing config; the service worker can cache an old
`config.js`.

## 4. Modes and main features

- **Guest mode:** anyone can browse pools and the map; signing in is required to post,
  join, message, change settings, or report a problem.
- **Member mode:** signup/login with Argon2id passwords and DB-tracked revocable sessions;
  profile/avatar/settings; create/edit pools with price tiers and image/document uploads;
  search/filter/sort; join/update/leave orders with MOQ rules enforced server-side;
  direct, group, organizer and support messaging with unread counts; support disputes;
  account deactivation.
- **Local demo mode:** self-contained sample data in browser storage (`#demo` or "Explore
  demo"), no server required.

## 5. Email, SMS and local development outbox

No real email or SMS credentials are configured by default:

| Setting | Default | Behaviour |
|---|---|---|
| `EMAIL_PROVIDER=none` | yes | `/auth/otp/request` and `/auth/password/reset` return honest `503` |
| `EMAIL_PROVIDER=local` | dev only | writes codes/links to git-ignored `backend/.local_outbox/*.json`; **no email is delivered** |
| `EMAIL_PROVIDER=resend` | opt-in | requires `RESEND_API_KEY` and `EMAIL_FROM` |
| `SMS_PROVIDER=none` | yes | `/me/verification/phone*` return honest `501` |
| `SMS_PROVIDER=twilio` | opt-in | requires `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_FROM_NUMBER` |

For local OTP/password-reset testing set `EMAIL_PROVIDER=local` in `backend/.env`, restart
the backend, and read codes from `backend/.local_outbox/`. Codes and reset tokens are
stored only as hashes, expire, and are single-use; nothing is returned in API responses.

## 6. Uploads and data storage

- SQLite DB: `backend/bulkpool.db` (16 tables at revision `0006_uploads_and_audit`:
  users, sessions, pools, tiers, attachments, memberships, quotes, conversations,
  messages, realtime_events, uploads, events, audit_logs, auth_credentials,
  auth_rate_limits, support_disputes).
- Files use a two-step signed-link flow: `POST /uploads` → `PUT <uploadUrl>` →
  `POST /uploads/{id}/complete` → pool `data.uploadIds`. Files are stored locally under
  `backend/uploads/` (git-ignored), validated by type/size/content, with a per-user quota
  (`USER_STORAGE_LIMIT_MB=200`) and signed download links. **S3/R2 storage from the
  earlier `main` branch is not wired into this backend** (local storage only).
- Real-time events are recorded in `realtime_events` and delivered via WebSockets
  (`/ws/conversations/{cid}`, `/ws/pools/{id}`) or `GET /events` polling. The frontend
  does not yet consume these; refreshing the page loads the latest state.

## 7. Tests

```powershell
cd C:\Users\MA\bulkpool\backend
.\.venv\Scripts\Activate.ps1
python -m pytest -q       # 39 passed (isolated temporary SQLite DB)
```

Tests never touch `backend/bulkpool.db`. Browser end-to-end tests from `main`
(`tests/e2e_*.py`) are included for reference; they were written against a different
backend configuration and are not part of the 39-test backend suite.

## 8. Honest limitations

- The frontend has no WebSocket/polling client and no supplier-quote UI; those backend
  features are available via API only.
- The frontend does not send the participation `consent` checkbox value, so the backend
  records `consent=false` honestly; it also ignores `Expired` status and shows the price
  tier at `goal` rather than current demand.
- No password-reset confirmation screen in the frontend (backend API
  `POST /auth/password/reset/confirm` only); account deletion is soft deactivation; no
  data export yet.
- Local-disk uploads, DB-polling cross-process real-time delivery, no CI/backup
  automation or production deployment configured. **This is a working local MVP, not a
  production-ready service.**

See `context.md`, `IMPLEMENTATION_PLAN.md`, `PROGRESS.md` and
`backend/README_BACKEND.md` for architecture, history and security decisions.
