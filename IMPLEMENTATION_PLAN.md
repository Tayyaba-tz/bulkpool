# BulkPool Implementation Plan

Ordered, incremental plan. Each step is testable on its own and stops for approval before
the next. See `context.md` for architecture and deployment notes, `PROGRESS.md` for the
execution log.

## Step 0 — Foundation & safety net ✅ (completed)
- Env-driven `app/core/config.py`, `.env.example`, git-ignored `.env`, no default `SECRET_KEY`.
- `alembic.ini`, `alembic/env.py`, `0001_initial_schema.py`; removed `create_all()` from `main.py`.
- `pytest.ini`, isolated test fixtures, 13 behavioral tests.
- Stopped tracking `backend/bulkpool.db` in Git (`git rm --cached`; file preserved).

## Step 2 — Pool API matches frontend contract ✅ (completed)
**Acceptance criteria (all met):**
- `POST /pools` and `PATCH /pools/{pool_id}` accept the frontend's multipart format:
  `data` (JSON string) + up to 8 `files`, and remain compatible with JSON clients.
- All frontend pool fields persisted and returned: `link`, `tiers`, `moqRange`, `tracking`,
  `attachments`, `thumb`, coordinates, `deadlineDate`, plus existing fields.
- Safe file handling: extension allowlist, size cap, empty-file/content-signature checks,
  randomized storage names, path-traversal sanitization, member/owner-only download,
  cleanup on failed requests or replacement.
- Validation mirrors the frontend form (name/description lengths, category/MOQ range/
  tracking enums, URL scheme, tier ordering, paired coordinates, ISO date, quantity bounds).
- Authorization unchanged: only owner can edit; join/leave/order behavior preserved.
- `422` responses return a single readable `{"detail": "..."}` string for the frontend.

**Design decisions:**
- Added `pool_tiers`, `pool_attachments` tables and 4 columns on `pools` in Alembic
  `0002_pool_details` (batch alter for SQLite/PostgreSQL/TiDB portability).
- New modules: `app/core/upload.py` (file validation/storage/thumbnails via Pillow),
  `app/services/pools.py` (serialization, persistence helpers, request parsing); router thin.
- `POST` uses `data.qty` as owner's initial membership (default `1` for legacy JSON);
  `PATCH` never modifies memberships because the frontend edit form sends total pool qty.
- `thumb` is generated as a JPEG data URI from the first uploaded image so the frontend's
  CSS `background-image` renders without needing authorization headers.
- Attachment download (`GET /pools/{id}/attachments/{attachment_id}`) is restricted to
  pool owner and members; images served from data URIs do not require this endpoint.

## Phase 3 — Core contract completion ✅ (completed)
**Completed:**
- **Profiles/support:** persistent notification settings (`users.settings_*`); `PATCH /me`
  supports `email` (unique, `EmailStr`, resets `emailVerified`), `phone` (resets
  `phoneVerified`), `location`, `bio` and validated image data-URI `avatar`; clients cannot
  grant `emailVerified`/`phoneVerified`; `POST/GET /support/disputes` stores and isolates
  per-user reports with pool validation (`app/routers/support.py`, `SupportDispute` table).
- **Pools/orders:** honest consent recording (`JoinIn.consent: Optional[bool] = None`;
  omitted = `False`, never faked `True`; preserves existing consent on updates);
  transaction-safe `locked_pool` (`SELECT ... FOR UPDATE` on RDBMS + per-pool RLock on
  SQLite) around join/leave demand checks; MOQ and order behavior preserved.
- **Messaging:** `Conversation.key` + `scope_user_id` persist frontend-compatible logical
  IDs (`group:<pool>`, `org:<pool>:<user>`, `support:<user>`) exposed in `/conversations`;
  auto-created on pool create/join and support listing; `resolve_conversation` validates
  membership for HTTP and WebSocket paths; accurate `unread` from `Message.created_at >
  ConversationMember.last_read_at` and `POST /conversations/{cid}/read`.
- **Quotes:** `QuoteIn`/`QuoteTierIn` validation (supplier name, expiry format, tier
  ordering/uniqueness, tax/shipping bounds), `uq_quote_tier` DB constraint, expired quote
  rejection on create and filtering on list, corrected tier eligibility/landed price/
  units-to-next-tier/MOQ/savings calculations (`app/services/quotes.py`).
- Alembic `0003_phase3_contract`; 6 new Phase 3 test modules/cases (24 total tests).

**Design decisions:**
- Logical conversation keys allow the untouched frontend (`group:`/`org:`/`support`) to work
  against real DB rows without inventing fake IDs; per-user support/organizer conversations
  prevent cross-user message leakage.
- SQLite cannot execute `FOR UPDATE`, so an in-process per-pool lock complements row locking
  on PostgreSQL/TiDB; the DB unique constraints remain the final integrity guarantee.
- Muted/archived remain client-side flags; `DELETE /me` stays soft deactivation (Phase 4
  will address permanent erasure and export).

## Phase 4 — Authentication and Security ✅ (completed)
**Completed:**
- **Password & tokens:** explicit Argon2id (`m=65536, t=3, p=4`, 32-byte hash, 16-byte salt),
  safe verification of malformed hashes, `needs_rehash` upgrade on login; JWT HS256 with
  `sub`, `jti`, `typ`, `iss`, `aud`, `iat`, `exp`; no insecure defaults.
- **Sessions (`sessions` table):** every token has a tracked row with `token_hash` (SHA-256),
  `expires_at`, `revoked_at`, `last_used_at`. `current_user` and `authenticate_websocket_token`
  validate claims + DB session + active user. `/auth/logout` revokes the current session;
  `DELETE /me`, `POST /me/password`, `POST /auth/password/reset/confirm` and email/phone
  changes revoke sessions appropriately. Pre-Phase-4 stateless tokens are intentionally
  rejected (unrevocable otherwise).
- **Rate limiting (`auth_rate_limits` table):** hashed IP/email scopes, DB unique constraint
  + savepoint-protected insert + `SELECT ... FOR UPDATE` on RDBMS for row creation/updates
  (safe across processes, not just Python locks); configurable login failure lockouts,
  per-IP/email signup, OTP request/verify, reset and reset-confirm limits; login attempts
  serialized per email; consistent error messages.
- **Email (`app/core/email.py`):** `EmailProvider` abstraction with Resend (`httpx`) or
  opt-in `local` outbox (`EMAIL_PROVIDER=local`, development only, git-ignored
  `.local_outbox/`, response wording never claims delivery); honest `503` when unconfigured.
  `POST /auth/otp/request`, `/auth/otp/verify`, `/auth/password/reset`,
  `/auth/password/reset/confirm`; 6-digit OTPs and 32-byte reset tokens stored only as
  keyed HMAC-SHA256 hashes, expiring, single-use, attempt-capped; prior OTPs invalidated
  on resend; no account enumeration; email verified on OTP or reset completion.
- **Phone (`app/core/sms.py`):** real Twilio verification when `SMS_PROVIDER=twilio` and
  `TWILIO_*` are configured; otherwise honest `501`; `phone_verified` only after valid code.
- **Hardening:** `EmailStr` on signup/login; mass-assignment ignored; security headers
  (`nosniff`, `DENY`, `no-referrer`, `Cache-Control: no-store` on `/auth`/`/me`, HSTS on
  HTTPS or `X-Forwarded-Proto: https` only when `TRUST_PROXY_HEADERS=true`); CORS allow-list
  with `max_age=600`; no secrets in logs/responses.
- Alembic `0004_auth_security`; 10 Phase 4 tests + 3 regression tests (34 total tests pass).

**Design decisions:**
- No Redis/new services: DB tables provide revocation, credential storage and rate limits
  shared across processes on PostgreSQL/TiDB; SQLite uses savepoints + unique constraints
  plus in-process locks for local development.
- `TRUST_PROXY_HEADERS` defaults to `false`: forwarded headers are never trusted unless
  explicitly enabled behind a TLS-terminating reverse proxy.

## Phase 5 — Real-Time Messaging & Pool Updates ✅ (completed)
**Completed:**
- **Durable event log (`realtime_events`, Alembic `0005_realtime_events`):** message sends and
  pool create/edit/join/leave publish events in the **same DB transaction** as the mutation;
  `db.flush()` in `_pool_event` fixes stale demand reads caused by `autoflush=False`.
- **WebSocket scalability/reliability (`app/services/realtime.py`, `EventHub` per app):**
  local immediate wake + DB polling fallback (`REALTIME_POLL_SECONDS=0.5`) for cross-process
  delivery on SQLite/PostgreSQL/TiDB — no Redis or extra service; lifespan-managed
  broadcaster; per-subscriber `"mine"` calculation (previously broadcast `True` to everyone);
  heartbeat (`REALTIME_HEARTBEAT_SECONDS=30`) and guaranteed cleanup on disconnect/error;
  dead sockets removed on send failure.
- **Endpoints:** `/ws/conversations/{cid}?token=...` (existing frontend-compatible path) and
  `/ws/pools/{pool_id}?token=...`, both enforcing JWT session validity and membership;
  `GET /events?after=&channel=&limit=` REST polling fallback with channel authorization.
- **Genuine integration defect fixed:** `leave_pool` now removes the user from the pool's
  `group:<pool>` conversation membership, preventing former members from reading/writing
  the group chat via HTTP or WebSocket.
- 4 focused Phase 5 tests (per-recipient delivery + cleanup, pool progress + `/events`,
  WS auth/revocation/leave-membership, cross-process DB polling visibility); 38 total tests.

**Design decisions:**
- A DB event log with per-process polling is portable across SQLite, PostgreSQL and TiDB
  and avoids premature Redis infrastructure; PostgreSQL `LISTEN/NOTIFY` can replace polling
  later if latency requirements grow.
- `EventHub` is per FastAPI app instance (lifespan), avoiding shared asyncio loops in
  multi-worker or test scenarios; `get_hub` initializes lazily for lifespan-less clients.

## Backlog (future work, not started)
- Matching/scoring API, duplicate merge suggestions, saved search alerts.
- Geospatial bounds/radius queries + geocoding proxy/cache/rate limit + location privacy.
- S3/R2-compatible upload storage with signed URLs (replacing local disk for production).
- Notifications (in-app table, email digests, push, Telegram), 80%/95%/48h/24h/2h triggers.
- DB job queue + scheduler, share/referral tracking, recurring orders, savings summary.
- Pool activity timeline, events/audit logs, `structlog`, CI, backups, uptime monitoring.
- Frontend (requires approval): WebSocket or `/events` client, quote UI, reset-confirm UI.
- Deployment: driver + `DATABASE_URL` for Neon PostgreSQL or TiDB Cloud; HTTPS deploy of
  frontend (GitHub Pages / Cloudflare Pages / Vercel) and backend (Render / Fly.io /
  Cloudflare Tunnel), Docker packaging.
- Events/audit tables, `structlog`, `pytest` CI, weekly `pg_dump`/DB backups, uptime monitor.
- Driver + `DATABASE_URL` for Neon PostgreSQL or TiDB Cloud; CORS with production origins;
  HTTPS deploy of frontend (GitHub Pages / Cloudflare Pages / Vercel) and backend
  (Render / Fly.io / Cloudflare Tunnel), Docker packaging.

## Long-term architecture principles
- Keep the frontend untouched unless explicitly approved; adapt backend to its contract.
- Simple layered structure: `core` (config/uploads) → `services` (rules) → `routers` (HTTP).
- Every schema change has an Alembic migration; tests run on isolated DBs, never real data.
- No secrets in source control; honest 501 over fake success; test behavior, not Swagger.
