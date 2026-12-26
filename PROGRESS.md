# BulkPool Progress Log

Branch: `backend-development`. No commits, pushes or deployments made.
Real `backend/bulkpool.db` was never modified by these implementation sessions; current
SHA-256 `1c123496ad6565255cab518f490da1e968b69c20529982b0251b668b586c5917`
(8 original tables, 1 user row created by the user; no `alembic_version` yet).

## 2026-12-25 — Step 0: Foundation & safety net ✅

**Changed:** `app/core/config.py`, `app/database.py`, `app/security.py`, `app/main.py`,
`.env.example`, local git-ignored `.env`, `alembic.ini`, `alembic/env.py`,
`alembic/script.py.mako`, `alembic/versions/0001_initial_schema.py`,
`tests/conftest.py`, `tests/test_foundation.py`, `backend/.gitignore`,
`backend/requirements.txt`, `backend/README_BACKEND.md`; `git rm --cached backend/bulkpool.db`.

**Verified:** `pytest -q` → 13 passed, 1 third-party warning.
`alembic upgrade head` + `alembic check` on fresh DB and `alembic stamp head` + `alembic check`
on a copy of the real DB → "No new upgrade operations detected".

## 2026-12-25 — Step 2: Pool API contract ✅

**Inspected:** `js/data.js:115-255` (`D.refresh`, `normalizePool`, `D.savePool`),
`js/pages/post.js:89-113`, `js/components.js:100`, `README.md:58-85`.

**Changed / added:**
- `app/core/config.py` — upload limits (`MAX_UPLOAD_MB=20`, `MAX_UPLOAD_FILES=8`,
  `ALLOWED_UPLOAD_EXT`, `UPLOAD_DIR`).
- `app/core/upload.py` (new) — safe filename sanitization, extension/size/empty/content
  signature validation, randomized disk storage with `.tmp` + atomic replace, cleanup on
  failure, Pillow EXIF-stripped 112px JPEG data-URI thumbnails.
- `app/models.py` — `Pool` gains `link`, `moq_range`, `tracking`, `thumb`; new
  `PoolTier` and `PoolAttachment` models with cascading relationships.
- `alembic/versions/0002_pool_details.py` (new) — additive migration with `batch_alter_table`.
- `app/schemas.py` — `PoolTierIn`, `PoolDataIn` (frontend-equivalent validation, derived
  `subtitle`/`city`, tier ordering/uniqueness/non-increasing price, paired coordinates,
  `date` parsing, link scheme check), `JoinIn.quantity` capped at 100000.
- `app/services/pools.py` (new) — `pool_status`, `pool_out` (full frontend Pool shape),
  `apply_pool_data`, `sync_tiers`, `replace_attachments`, `parse_pool_request`
  (multipart `data`+`files` or JSON), `handle_pool_files`.
- `app/routers/pools.py` — rewritten thin router using services; `GET /pools/{id}/attachments/{attachment_id}`
  (owner/member-only FileResponse with `nosniff`); rollback + file cleanup on commit failure;
  preserved join/leave/order/MOQ rules.
- `app/main.py` — `RequestValidationError` handler returning string `{"detail": "..."}`.
- `backend/.gitignore` — `uploads/`; `.env.example` — upload vars + GitHub Pages CORS note;
  `requirements.txt` — `Pillow`; `pytest.ini`; `tests/conftest.py` — isolated `UPLOAD_DIR`;
  `tests/test_pool_contract.py` (new, 5 tests).
- Root docs: `context.md`, `IMPLEMENTATION_PLAN.md`, `PROGRESS.md` (new);
  `backend/README_BACKEND.md` updated.

**Verified:**
- Full suite `python -m pytest -q` → **18 passed, 1 warning** (Starlette `httpx`/`httpx2`
  deprecation warning from installed library; 13 Step 0 tests + 5 Step 2 tests).
- Alembic on fresh DB: `0001_initial` → `0002_pool_details` → `alembic check` →
  "No new upgrade operations detected".
- Alembic on a **copy** of the real DB: `stamp 0001_initial` → `upgrade head` →
  `alembic check` → clean, version `0002_pool_details`; original DB hash unchanged.
- Manual request-level checks: multipart create with PNG/PDF/TXT, tier/link/tracking/
  attachment/thumbnail persistence, `GET /pools` and `GET /orders` after refresh,
  owner/member/non-member attachment authorization, edit replacing files and tiers,
  validation errors (single string `detail`), unsafe file rejection, join/leave/consent/orders.

## 2026-12-25 — Phase 3: Core contract completion ✅

**Inspected:** `backend/app/routers/{profile,messages,quotes,pools,auth}.py`, `app/models.py`,
`alembic/versions/0001..0002`, `js/data.js`, `js/pages/{account,messages,pool,post,static}.js`,
`README.md:58-85`. Real `backend/bulkpool.db` (1 user row, no alembic_version) preserved:
SHA-256 `1c123496ad6565255cab518f490da1e968b69c20529982b0251b668b586c5917`.

**Changed / added:**
- `app/models.py`, `alembic/versions/0003_phase3_contract.py` *(new)* — `users` gains
  `avatar`, `phone_verified` and 4 `settings_*` columns; `conversations` gains unique `key`
  and `scope_user_id`; `quote_tiers` unique `(quote_id, min_qty)`; new `support_disputes` table.
- `app/services/accounts.py` *(new)* + `app/routers/profile.py`, `app/routers/auth.py` —
  persistent settings, `EmailStr` email uniqueness, verified image data-URI avatar, server
  enforcement that clients cannot grant verification flags.
- `app/routers/support.py` *(new)* + `app/main.py` — real `POST/GET /support/disputes`
  with pool validation and per-user isolation; removed GET stub.
- `app/routers/pools.py` — `locked_pool` (`with_for_update()` on RDBMS + per-pool RLock on
  SQLite) around join/leave; honest consent (`None` → `False`, preserve on update); auto
  creation of group/organizer conversations on create/join.
- `app/services/conversations.py` *(new)* + `app/routers/messages.py` — logical frontend IDs
  (`group:<pool>`, `org:<pool>:<user>`, `support:<user>`), auto-created/resolved with
  membership enforcement on HTTP and WebSocket; accurate `unread` via `last_read_at`.
- `app/services/quotes.py` *(new)* + `app/routers/quotes.py`, `app/schemas.py` — validated
  tiers/supplier/expiry, expired quote rejection/filtering, corrected eligibility/landed
  price/next-tier/MOQ/savings math.
- `requirements.txt` — `email-validator`; `tests/__init__.py`, `tests/test_phase3.py` *(new, 6 tests)*;
  updated `context.md`, `IMPLEMENTATION_PLAN.md`, `PROGRESS.md`, `backend/README_BACKEND.md`.

**Verified:**
- Full suite `python -m pytest -q` → **24 passed, 1 warning** (Starlette `httpx`/`httpx2`
  deprecation warning from installed library; 18 existing + 6 Phase 3 tests).
  Phase 3 tests cover settings/profile persistence & invalid/unsafe inputs, dispute storage
  and isolation, honest consent, 8-thread concurrent join MOQ protection, logical chat IDs,
  auto conversations, unread/read tracking, authorization, WebSocket logical IDs, quote
  validation, expiry enforcement, DB uniqueness constraint and tier/savings math.
- Alembic on fresh DB: `0001_initial` → `0002_pool_details` → `0003_phase3_contract` →
  `alembic check` → "No new upgrade operations detected".
- Alembic on a **copy** of the real DB: `stamp 0001_initial` → `upgrade head` →
  `check` → clean, version `0003_phase3_contract`, 1 user row preserved, 12 tables;
  original DB hash unchanged.
- For your real DB: `cd backend; alembic upgrade head` (or `alembic stamp 0001_initial`
  first if it has no `alembic_version` yet).

## 2026-12-26 — Phase 4: Authentication and Security ✅

**Changed / added (initial implementation):**
- `app/core/config.py`, `.env.example`, `backend/.gitignore` — provider, proxy-trust,
  session and rate-limit settings; `.local_outbox/` ignored.
- `app/core/email.py`, `app/core/sms.py`, `app/core/time.py` *(new)* — Resend/local-outbox
  email provider, optional Twilio SMS provider, UTC helpers.
- `app/models.py`, `alembic/versions/0004_auth_security.py` *(new)* — `sessions`,
  `auth_credentials`, `auth_rate_limits` tables with unique indexes.
- `app/security.py`, `app/services/auth.py` *(new)*, `app/services/rate_limit.py` *(new)* —
  Argon2id, JWT with `jti`, active-session checks (HTTP + WebSocket), single-use hashed
  credentials, DB-backed rate limits/lockouts.
- `app/routers/auth.py`, `app/routers/profile.py`, `app/routers/messages.py`,
  `app/schemas.py`, `app/main.py` — session lifecycle, OTP/reset endpoints, phone
  verification, `POST /me/password`, security headers, CORS `max_age`.
- `tests/conftest.py`, `tests/test_foundation.py`, `tests/test_phase4.py` *(new)* —
  auth/session/rate-limit/OTP/reset/phone/authorization tests.

**Finalization (same phase):**
- Fixed off-by-one in `test_signup_otp_and_reset_rate_limits` without weakening limits.
- Fixed concurrent `AuthRateLimit` row-creation race using savepoint + unique constraint +
  `SELECT ... FOR UPDATE` (`_ensure_row`) for SQLite/PostgreSQL/TiDB, plus 4-process
  regression test.
- Local outbox responses now state that no email was delivered; added test.
- HSTS honors `X-Forwarded-Proto` only when `TRUST_PROXY_HEADERS=true`; added test.
- Removed unused imports (`needs_rehash`, `timezone`, test imports) and formatting cleanup.

**Verified:**
- Full suite `python -m pytest -q` → **34 passed, 1 warning** (Starlette `httpx`/`httpx2`
  deprecation warning from installed library).
- Alembic on fresh DB and on a **copy** of the real DB (`stamp 0001_initial` → `upgrade head`
  → `check`): "No new upgrade operations detected"; copy version `0004_auth_security`,
  1 user row preserved, 15 tables; real DB SHA-256 unchanged.

## 2026-12-26 — Phase 5: Real-Time Messaging & Pool Updates ✅

**Changed / added:**
- `app/models.py`, `alembic/versions/0005_realtime_events.py` *(new)* — `realtime_events`
  table with indexed `channel`, `event_type`, `payload_json`, `actor_id`, `created_at`.
- `app/services/realtime.py` *(new)* — `publish`, `ConnectionManager` (per-subscriber
  `"mine"`), `EventBroadcaster` (local wake + DB polling fallback, `REALTIME_POLL_SECONDS`),
  `EventHub` (per-app lifespan), `authorized_events` / `authorized_channels`.
- `app/main.py` — lifespan starts/stops hub; includes `/events` router.
- `app/routers/messages.py` — publishes `message_created` in message transaction; WS
  `/ws/conversations/{cid}` + `/ws/pools/{pool_id}` with JWT session + membership checks,
  `"ready"`/`"ping"` heartbeats and guaranteed cleanup on every exit path.
- `app/routers/pools.py` — publishes `pool_created`/`pool_updated` events on create/edit/
  join/leave, with `db.flush()` before demand calculation (`autoflush=False` defect fix);
  `leave_pool` revokes group chat membership.
- `app/core/config.py`, `.env.example` — `REALTIME_POLL_SECONDS`, `REALTIME_HEARTBEAT_SECONDS`.
- `tests/test_phase5.py` *(new, 4 tests)*.

**Verified:**
- Full suite `python -m pytest -q` → **38 passed, 1 warning** (Starlette `httpx`/`httpx2`
  deprecation from installed library).
- Alembic on fresh DB and on a **copy** of the real DB (`stamp 0001_initial` → `upgrade head`
  → `check`): "No new upgrade operations detected"; copy version `0005_realtime_events`,
  1 user row preserved, 16 tables; real DB SHA-256 unchanged.

## Remaining issues (backlog / requires frontend or provider config)
1. **Frontend (do not modify without approval):** no WebSocket or `/events` client yet,
   so live updates are backend-only; no `/quotes` UI, no password-reset confirm screen,
   no `consent` sent on join, ignores `Expired`, broken SW path `js/main.js:10`
   (`'sw.js'` vs `js/sw.js`), `sel.estPrice` uses `goal` rather than current demand.
2. **Providers:** `EMAIL_PROVIDER=none` → honest 503 for OTP/reset; `SMS_PROVIDER=none` →
   honest 501 for phone verification; configure `.env` as needed.
3. **Auth limitations:** `DELETE /me` is soft deactivation (no permanent erasure or data
   export); no refresh tokens; legacy pre-Phase-4 tokens rejected after 0004; WS JWT in
   query string; no security audit log yet.
4. **Backlog / scale:** cross-process delivery uses DB polling (`REALTIME_POLL_SECONDS`),
   not PostgreSQL `LISTEN/NOTIFY` or Redis; local-disk uploads (move to S3/R2), client-only
   muted/archived flags, no activity timeline, matching, geocoding proxy, notifications,
   job queue, CI/backups/monitoring.

## Next step (awaiting approval)
Assigned backend tasks (1, 2, 4, 6) are complete. Stop for review; no further phase started.
