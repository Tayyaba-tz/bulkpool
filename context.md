# BulkPool — Project Context (for humans and AI assistants)

> **Checkpoint: end of Phase 5 (Real-Time Messaging and Pool Updates)** (2026-12-26). All four
> assigned backend tasks are functionally complete locally, including durable DB-backed
> real-time delivery for messages and pool progress, cross-process event polling, WebSocket
> auth/cleanup and REST event fallback. 38 automated tests pass. No commits, pushes or
> deployments have been made.

## 1. What BulkPool is

A collective / group-buying coordination platform ("BUYING POWER, SHARED"). People post
product requests with quantity, location and deadline; related demand pools together until
the supplier's **MOQ** is reached; members then review supplier quotes together. The app
**never processes payments, ships goods or places orders automatically** — member-led at
every stage. Base sample city: Karachi. Team: 3 members; frontend already built and deployed
at `https://bulkpool.vercel.app`, repo `https://github.com/Tayyaba-tz/bulkpool`.

Source of truth for requirements: `bulkpool project info.docx` (full feature spec, tech
direction, development principles and assigned tasks).

## 2. Your assigned backend tasks

1. **User accounts and security** — signup/login, email OTP/magic links, sessions,
   password security, rate limits/lockouts, profile, deletion/data export, phone OTP.
2. **Pools and orders** — CRUD/search/filter/sort, statuses (`Gathering`, `Almost There`,
   `MOQ Reached`, `Expired`), join/update/leave, consent, total demand, orders, pre-MOQ
   deletion enforced server-side, activity timeline.
4. **Supplier quotes and price comparison** — multiple quotes, quantity tiers, supplier
   MOQ, shipping/taxes/expiry, landed unit price, next-tier gap, individual vs group savings.
6. **Messaging and real-time updates** — 1:1 and pool group chats, read/unread, WebSockets
   with polling fallback, support conversations.

Other doc features (matching, map/geocoding backend, notifications, uploads beyond pool
reference files, background jobs, events/audit, CI/backups) are the wider backlog.

## 3. Repository layout and architecture

```
bulkpool/                 # static vanilla-JS frontend (root = deployable static site)
  index.html, css/, js/, fonts/, icons/, vendor/, manifest.webmanifest, offline.html
  js/config.js            # apiBase = 'http://127.0.0.1:8000' for local live mode
  js/data.js              # authoritative frontend API contract (demo + live adapters)
  README.md               # frontend docs + live-mode contract table (lines 58-85)
  context.md              # this file
  IMPLEMENTATION_PLAN.md  # phased roadmap and decisions
  PROGRESS.md             # checkpoint log
backend/
  app/core/config.py      # env-driven settings (DATABASE_URL, SECRET_KEY, CORS, limits, providers)
  app/core/{email,sms,upload,time}.py  # provider abstractions, safe uploads, UTC helpers
  app/database.py, app/models.py, app/schemas.py, app/security.py
  app/services/           # accounts, auth, pools, conversations, quotes, rate_limit, realtime
  app/routers/            # auth, profile, pools, quotes, messages, support, events (thin HTTP)
  app/main.py             # FastAPI app + lifespan, CORS, security headers, 422 detail, /health
  alembic/                # 0001..0005 (0005_realtime_events)
  tests/                  # pytest + TestClient, isolated temp SQLite DB (never touches real DB)
  .env.example, .env (git-ignored), pytest.ini, requirements.txt, README_BACKEND.md
```

**Architecture decisions:** FastAPI + sync SQLAlchemy 2.0 + Pydantic v2 + Alembic + pytest.
Sync endpoints run in FastAPI's thread pool and work on SQLite (dev/tests) and PostgreSQL/TiDB
(production) via a DB driver; only WebSocket handlers are `async`. Secrets and provider
credentials come only from environment / git-ignored `backend/.env`; `SECRET_KEY` has no
default and must be >= 32 chars. `Base.metadata.create_all()` is removed from startup —
schema changes go through Alembic. Pool demand changes use `SELECT ... FOR UPDATE` on
RDBMS + per-pool SQLite lock; rate limits use DB unique constraints + savepoints + row locks.

**Security decisions (Phase 4):** Argon2id (64 MiB, t=3, p=4) with rehash-on-login; every JWT
has a `jti` tracked in `sessions` with SHA-256 token hash and `revoked_at`, validated on both
HTTP and WebSocket. Logout, password change/reset, email/phone change and deactivation revoke
sessions. Rate limits/lockouts are DB-backed with hashed IP/email scopes and configurable
windows. OTPs and reset tokens are stored only as keyed HMAC-SHA256 hashes, single-use,
expiring, attempt-capped. Email via Resend or opt-in `local` outbox (never claims delivery);
SMS via optional Twilio; otherwise honest 503/501. `X-Forwarded-*` is ignored unless
`TRUST_PROXY_HEADERS=true`, including for HSTS.

## 4. How to run locally (for testing)

Nothing starts automatically. Two terminals are required:

```powershell
# Terminal 1 — backend API (port 8000)
cd C:\Users\MA\bulkpool\backend
.\.venv\Scripts\Activate.ps1
python -m uvicorn main:app --reload       # http://127.0.0.1:8000/docs, /health

# Terminal 2 — frontend static server (port 5500; 5000 also CORS-allowed)
cd C:\Users\MA\bulkpool
py -m http.server 5500                     # http://localhost:5500/#login
```

Then hard-reload (`Ctrl+F5`) so the browser loads `js/config.js` with
`apiBase: 'http://127.0.0.1:8000'`. Backend tests: `cd backend; python -m pytest -q`.
Alembic: `cd backend; alembic upgrade head` (see `PROGRESS.md` for adopting the existing DB).
For local email verification/reset testing set `EMAIL_PROVIDER=local` in `backend/.env` and
read codes/links from `backend/.local_outbox/` (no real email is sent).

## 5. Phase map and current position

| Phase | Scope | Status |
|---|---|---|
| **Step 0 — Foundation & safety net** | Env config, no default secret, Alembic baseline, pytest harness | ✅ Done |
| **Step 2 — Pool API contract** | Multipart `POST/PATCH /pools`, persist all fields/tiers/attachments, safe files, tests | ✅ Done |
| **Phase 3 — Core contract completion** | Persistent settings/email/avatar, disputes, honest consent, concurrency-safe joins, logical conversation IDs + unread/read tracking, quote validation/expiry/pricing | ✅ Done |
| **Phase 4 — Authentication and Security** | Argon2id, DB-backed revocable sessions, rate limits/lockouts, email OTP/reset, optional phone verification, security headers | ✅ Done |
| **Phase 5 — Real-Time Messaging & Pool Updates** | Durable `realtime_events` log, WebSocket hub + cross-process polling, pool-progress events, per-recipient `"mine"`, WS auth/cleanup, `/events` REST fallback, leave-pool chat revocation | ✅ Done |
| **Backlog (future work)** | Matching, geocoding/spatial search, S3/R2 uploads, notifications & job queue, events/audit, CI/backups, deployment; frontend WS/quote UI/reset-confirm UI with approval | ⬜ Not started |

**Overall:** all four assigned backend tasks are functionally complete locally (38 automated
tests); external providers, broader platform backlog and deployment remain. Frontend UI is
~90% complete and unchanged.

## 6. Known unresolved issues (as of Phase 4)

- **Providers not configured by default:** `EMAIL_PROVIDER=none` → `/auth/otp/request` and
  `/auth/password/reset` return honest `503`; `SMS_PROVIDER=none` → phone endpoints return
  honest `501`. Configure `RESEND_API_KEY`/`EMAIL_FROM` or `EMAIL_PROVIDER=local` (dev only)
  and `TWILIO_*` as documented in `backend/.env.example`.
- **Frontend gaps (do not modify without approval):** no password-reset confirm screen
  (`POST /auth/password/reset/confirm` is API-only; outbox link points to `/#reset-password`),
  does not send `consent` on join, does not call `/quotes`, has no WebSocket/polling client,
  ignores `Expired`, broken SW path `js/main.js:10` (`'sw.js'` vs `js/sw.js`), `sel.estPrice`
  uses `goal` rather than current demand.
- **Remaining auth limitations:** `DELETE /me` is soft deactivation (no permanent erasure or
  `GET /me/export`); no refresh tokens (access tokens are short-lived and revocable); legacy
  pre-Phase-4 stateless tokens are rejected once migration 0004 is applied (users sign in
  once again); WebSocket JWT in query string (proxy logs) retained for browser API
  compatibility; no security audit log yet.
- **Real-time / production scale:** the frontend has **no WebSocket or polling client**, so
  live updates are not visible in the UI until frontend work is approved; cross-process
  delivery uses DB polling (`REALTIME_POLL_SECONDS`, default 0.5s), not Redis or
  `LISTEN/NOTIFY` (PostgreSQL LISTEN/NOTIFY remains a future optimization); local-disk
  uploads (move to S3/R2), client-only muted/archived flags, PostgreSQL/TiDB driver listed
  in requirements but not installed in local SQLite venv, no CI/backups/monitoring.

## 7. Deployment compatibility (GitHub Pages, Cloudflare, TiDB)

- **GitHub Pages serves static files only** — it can host this repository root directly
  (no build step), but **cannot run FastAPI/Python**. Point `js/config.js` `apiBase` to a
  separately hosted backend and add `https://<username>.github.io` to backend `CORS_ORIGINS`.
  GitHub Pages also cannot serve WebSockets; the API/WS must live on a Python host.
- **With your TiDB + Cloudflare accounts:** Cloudflare Pages (frontend) + Cloudflare
  DNS/WAF/Tunnel + a Python host (Render/Fly.io/VPS via Cloudflare Tunnel) + TiDB Cloud
  Serverless (`mysql+pymysql://...`). TiDB is MySQL-compatible and works with the current
  models, but has no PostGIS/pg_trgm/LISTEN-NOTIFY, so spatial/matching/fan-out need
  MySQL-friendly equivalents.
- **Doc-exact stack:** Vercel (frontend) + Render (FastAPI) + Neon PostgreSQL (PostGIS,
  pg_trgm, `LISTEN/NOTIFY`, `SKIP LOCKED`).
- Never commit `.env`, `*.db`, `uploads/`, `.local_outbox/`, keys or secrets. Do not push or
  deploy without explicit approval.

## 8. Rules for AI assistants working here

1. Work **one step at a time**; stop after the requested step and report exact changes and
   test results. No commits, pushes or deploys without permission.
2. **Do not modify frontend files** unless explicitly asked. Treat `README.md:58-85` and
   `js/data.js` as the API contract; adapt the backend to it.
3. Add Alembic migrations for every schema change; never edit the real `backend/bulkpool.db`
   directly or use `create_all()` at startup.
4. Write behavioral `pytest` tests (real request formats, authorization, persistence,
   error messages) and run the full suite after each step.
5. Never fake success or leave unfinished features disguised as complete — explicit 501/503
   is acceptable, silent no-ops are not.
6. Update `context.md`, `IMPLEMENTATION_PLAN.md` and `PROGRESS.md` after every meaningful step.
