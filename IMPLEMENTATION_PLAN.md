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

## Step 3 — Remaining contract gaps (next)
- Persist `/me/settings`; allow `email`/`avatar` in `PATCH /me`; real `DELETE /me` +
  `GET /me/export`; send/store `consent` on join.
- Conversations: integer ID contract or server-side resolver for `group:`/`org:`, auto
  pool group chat on create/join, compute real `unread` from `last_read_at`, support chat.
- `POST /support/disputes` with storage and status.
- Report `Expired` status consistently; enforce quote expiry.
- Frontend later (with approval): WebSocket client + polling fallback, quote UI, share links.

## Step 4 — Auth & account security
- Email OTP / magic links / password reset (Resend), phone OTP, email/phone verification flags.
- Rate limiting (`slowapi`), login attempt limits and temporary account locks.
- Refresh tokens / revocation (DB-backed), real logout, CSRF review, `EmailStr` validation.
- Concurrency-safe joins/leaves with `SELECT ... FOR UPDATE` on the pool row; activity timeline.

## Step 5 — Platform features
- Matching/scoring API, duplicate merge suggestions, saved search alerts.
- Geospatial bounds/radius queries + geocoding proxy/cache/rate limit + location privacy.
- S3/R2-compatible upload storage with signed URLs (replacing local disk for production).
- Notifications (in-app table, email digests, push, Telegram), 80%/95%/48h/24h/2h triggers.
- DB job queue + scheduler, share/referral tracking, recurring orders, savings summary.

## Step 6 — Production hardening & deployment
- Events/audit tables, `structlog`, `pytest` CI, weekly `pg_dump`/DB backups, uptime monitor.
- Driver + `DATABASE_URL` for Neon PostgreSQL or TiDB Cloud; CORS with production origins;
  HTTPS deploy of frontend (GitHub Pages / Cloudflare Pages / Vercel) and backend
  (Render / Fly.io / Cloudflare Tunnel), Docker packaging.

## Long-term architecture principles
- Keep the frontend untouched unless explicitly approved; adapt backend to its contract.
- Simple layered structure: `core` (config/uploads) → `services` (rules) → `routers` (HTTP).
- Every schema change has an Alembic migration; tests run on isolated DBs, never real data.
- No secrets in source control; honest 501 over fake success; test behavior, not Swagger.
