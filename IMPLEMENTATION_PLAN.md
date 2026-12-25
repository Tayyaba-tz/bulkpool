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

## Phase 4 — Auth & platform services (next)
- Email OTP / magic links / password reset (Resend), phone OTP, verification workflows.
- Rate limiting (`slowapi`), login attempt limits and temporary account locks.
- Refresh tokens / revocation (DB-backed), real logout, CSRF review, real deletion + export.
- Pool activity timeline table; matching API; geocoding proxy/cache + spatial search.
- S3/R2 upload storage with signed URLs; notifications & DB job queue; share/referral,
  recurring orders, savings summary.

## Step 5 — Platform features
- Matching/scoring API, duplicate merge suggestions, saved search alerts.
- Geospatial bounds/radius queries + geocoding proxy/cache/rate limit + location privacy.
- S3/R2-compatible upload storage with signed URLs (replacing local disk for production).
- Notifications (in-app table, email digests, push, Telegram), 80%/95%/48h/24h/2h triggers.
- DB job queue + scheduler, share/referral tracking, recurring orders, savings summary.

## Phase 5 — Production hardening & deployment
- Events/audit tables, `structlog`, `pytest` CI, weekly `pg_dump`/DB backups, uptime monitor.
- Driver + `DATABASE_URL` for Neon PostgreSQL or TiDB Cloud; CORS with production origins;
  HTTPS deploy of frontend (GitHub Pages / Cloudflare Pages / Vercel) and backend
  (Render / Fly.io / Cloudflare Tunnel), Docker packaging.

## Long-term architecture principles
- Keep the frontend untouched unless explicitly approved; adapt backend to its contract.
- Simple layered structure: `core` (config/uploads) → `services` (rules) → `routers` (HTTP).
- Every schema change has an Alembic migration; tests run on isolated DBs, never real data.
- No secrets in source control; honest 501 over fake success; test behavior, not Swagger.
