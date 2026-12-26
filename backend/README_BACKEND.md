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
(`DATABASE_URL`, `SECRET_KEY`, `ACCESS_TOKEN_MINUTES`, `CORS_ORIGINS`, provider credentials,
rate limits, `TRUST_PROXY_HEADERS`) is read from environment variables / the git-ignored
`.env`. SQLite (`sqlite:///./bulkpool.db`) is the local default; set `DATABASE_URL` to
PostgreSQL or TiDB for deployment.

### Existing local database

An existing SQLite database that already has the original 8 tables can adopt all migrations
without touching its data:

```powershell
alembic stamp 0001_initial   # only if it has no alembic_version table yet
alembic upgrade head         # applies 0002..0006 including 0006_uploads_and_audit
alembic check
```

Tokens issued before migration 0004 have no tracked session and are intentionally rejected
after upgrading; users sign in once again.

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

## Authentication and security (Phase 4)

- **Password hashing:** Argon2id (`m=65536`, `t=3`, `p=4`), transparent rehash on login.
- **Sessions:** JWT HS256 (`sub`, `jti`, `typ`, `iss`, `aud`, `iat`, `exp`) plus a DB
  `sessions` row storing `token_hash`, expiry and `revoked_at`. `current_user` and WebSocket
  handshake validate the token **and** the session. `/auth/logout` revokes that session;
  password change/reset, email/phone change and `DELETE /me` revoke sessions.
- **Rate limits & lockouts:** DB-backed `auth_rate_limits` with hashed IP/email scopes,
  configurable windows in `.env.example`, `SELECT ... FOR UPDATE` + savepoint-protected
  row creation so limits are shared across backend processes on PostgreSQL/TiDB.
- **Email verification & password recovery:** `POST /auth/otp/request`, `/auth/otp/verify`,
  `/auth/password/reset`, `/auth/password/reset/confirm`. Codes/tokens are random, stored
  only as HMAC-SHA256 hashes, expiring, attempt-capped and single-use.
  - `EMAIL_PROVIDER=resend`: requires `RESEND_API_KEY` and `EMAIL_FROM`.
  - `EMAIL_PROVIDER=local` (development only, `APP_ENV != production`): writes messages
    to git-ignored `.local_outbox/`; **no real email is delivered** and API wording says so.
  - `EMAIL_PROVIDER=none` (default): endpoints return honest `503`, never fake delivery.
- **Phone verification:** `SMS_PROVIDER=twilio` with `TWILIO_ACCOUNT_SID`,
  `TWILIO_AUTH_TOKEN`, `TWILIO_FROM_NUMBER` enables real hashed OTP verification; otherwise
  `/me/verification/phone*` return honest `501`. `phone_verified` is only set on success.
- **Headers & proxy trust:** `nosniff`, `DENY`, `no-referrer`, `Cache-Control: no-store` on
  `/auth` and `/me`, HSTS on HTTPS or `X-Forwarded-Proto: https` only when
  `TRUST_PROXY_HEADERS=true` (default false — forwarded headers are never trusted blindly).
- **No secrets logged or returned** in API responses; provider failures return generic errors.

## Real-time events (Phase 5)

- `realtime_events` table records `message_created` and `pool_created` / `pool_updated`
  events in the same DB transaction as the underlying mutation.
- WebSockets: `/ws/conversations/{cid}?token=JWT` (frontend-compatible logical IDs
  `group:<pool>`, `org:<pool>`, `support`, or numeric ID) and `/ws/pools/{id}?token=JWT`.
  Both verify the JWT session and membership; connections receive `ready` / `ping`
  heartbeats and are cleaned up on every exit path.
- Each WebSocket message includes `type`, `channel`, `eventId`, and `data`; for
  `message_created`, `mine` is computed per recipient from `senderId` (never broadcast as
  `true` to everyone).
- Scalability: each backend process wakes its local hub immediately on local writes and
  polls the DB event log (`REALTIME_POLL_SECONDS=0.5`) for writes from other processes —
  no Redis or extra service. `EventHub` is per FastAPI app (lifespan-managed).
- REST fallback: `GET /events?after=<id>&channel=<channel>&limit=50` returns authorized
  events with `latestId` for clients where WebSockets are unavailable.
- Frontend currently has **no WebSocket or polling client**, so live updates are not yet
  shown in the UI (frontend changes require approval).

## Two-step uploads & audit (integration with `main` frontend)

- `0006_uploads_and_audit`: `uploads`, `events`, `audit_logs` tables and
  `users.storage_limit_mb`. `core/logs.py` provides JSON structured logging (`structlog`).
- `POST /uploads {filename,size}` → `{id, uploadUrl, method:"PUT", headers, expiresIn}`;
  browser `PUT <uploadUrl>` (signature, no bearer); `POST /uploads/{id}/complete`;
  `DELETE /uploads/{id}`; `GET /me/storage`; pools accept `data.uploadIds`;
  `GET /pools/{id}/attachments/{id}/link`, `GET /files/{id}?expires=&signature=`,
  `DELETE /pools/{id}/attachments/{id}`.
- Files are stored locally in `UPLOAD_DIR` with content validation, per-user quota and
  randomized names. S3/R2 support from `main` is **not** active here.

## Tests

```powershell
python -m pytest -q
```

Tests run against an isolated temporary SQLite database created from the Alembic
migrations, so your local `bulkpool.db` is never touched.

## Implemented backend core (behavior verified by 39 pytest tests)
- Argon2id hashing, revocable DB sessions, real logout, password change/reset, email OTP,
  optional Twilio phone verification, DB-backed rate limits/lockouts, security headers
- Persistent `GET/PATCH /me` (email, phone, location, bio, validated image avatar),
  persistent `PUT /me/settings`, server-enforced verification flags, soft deactivation
- `POST/GET /support/disputes` with pool validation and per-user isolation
- Multipart `POST/PATCH /pools` matching the frontend form, including persisted
  `link`, `tiers`, `moqRange`, `tracking`, attachment metadata and image thumbnails
- Concurrency-safe join/leave (`SELECT ... FOR UPDATE` + SQLite per-pool lock),
  honest consent recording, server-side status and order listing
- Validated supplier quotes with expiry enforcement and landed-price/tier/savings math
- Frontend-compatible conversation IDs (`group:<pool>`, `org:<pool>`, `support`),
  auto-created pool/support chats, membership checks, accurate unread/read tracking,
  messages and WebSocket broadcast

## Known gaps (not disguised as complete)
- Frontend still does not send `consent`, call `/quotes`, consume WebSocket/`/events`
  updates, handle `Expired`, or provide a password-reset confirmation screen (backend
  confirm endpoint is API-only); muted/archived flags remain client-only.
- `DELETE /me` is soft deactivation; no personal data export yet; no refresh tokens
  (access tokens are short-lived and revocable); no security audit log yet.
- SQLite is the local default. Set `DATABASE_URL` (and install the matching driver)
  for PostgreSQL/TiDB before deployment. Uploads use local disk (use S3/R2 in production).
- Cross-process real-time delivery uses DB polling (`REALTIME_POLL_SECONDS`), not
  PostgreSQL `LISTEN/NOTIFY`; events/audit tables exist but are not yet surfaced in the
  UI; matching, geocoding proxy, notifications, S3/R2 storage and job queue remain on the
  broader backlog.
- This is a development MVP, not production-ready. Never commit `.env`, database
  files, uploads, `.local_outbox/`, or secrets.
