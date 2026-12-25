# BulkPool — Project Context (for humans and AI assistants)

> **Checkpoint: end of Step 2** (2026-12-25). Backend pool API now matches the frontend's
> live multipart contract. No commits, pushes or deployments have been made.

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
  app/core/config.py      # env-driven settings (DATABASE_URL, SECRET_KEY, CORS, upload limits)
  app/core/upload.py      # safe upload validation, randomized storage, Pillow thumbnails
  app/database.py, app/models.py, app/schemas.py, app/security.py
  app/services/pools.py   # pool serialization, tier/attachment persistence, request parsing
  app/routers/            # auth, profile, pools, quotes, messages (thin HTTP layer)
  app/main.py             # FastAPI app, CORS, string-detail 422 handler, /health
  alembic/                # 0001_initial, 0002_pool_details (schema via migrations only)
  tests/                  # pytest + TestClient, isolated temp SQLite DB (never touches real DB)
  .env.example, .env (git-ignored), pytest.ini, requirements.txt, README_BACKEND.md
```

**Architecture decisions:** FastAPI + sync SQLAlchemy 2.0 + Pydantic v2 + Alembic + pytest.
Sync endpoints run in FastAPI's thread pool and work identically on SQLite (dev/tests) and
PostgreSQL/TiDB (production) via a DB driver; only WebSocket handlers are `async`. Secrets
and config come only from environment / git-ignored `backend/.env`; `SECRET_KEY` has no
default and must be >= 32 chars. `Base.metadata.create_all()` is removed from startup —
schema changes go through Alembic.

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

## 5. Phase map and current position

| Phase | Scope | Status |
|---|---|---|
| **Step 0 — Foundation & safety net** | Env config, no default secret, Alembic baseline, pytest harness | ✅ Done (Step 1) |
| **Step 2 — Pool API contract** | Multipart `POST/PATCH /pools`, persist all fields/tiers/attachments, safe files, tests | ✅ Done (Step 2) |
| **Step 3 — Remaining contract gaps** | `/me/settings` persistence, `email`/`avatar` patch, consent in join, group chat IDs, unread counts, `POST /support/disputes`, quote expiry, frontend WS client + polling | ⬜ Next |
| **Step 4 — Auth & account completeness** | Email OTP/magic links, password reset, phone OTP, rate limits/lockouts, refresh/revocation, real deletion + data export, concurrency-safe joins (`FOR UPDATE`) | ⬜ Not started |
| **Step 5 — Quotes/matching/notifications/jobs** | Quote UI, matching API, geocoding proxy/cache + spatial search, notifications & DB job queue, share/referral, recurring orders, savings summary | ⬜ Not started |
| **Step 6 — Production hardening & deploy** | Events/audit, structlog, CI, backups, uptime monitoring, HTTPS deploy | ⬜ Not started |

**Overall:** ~30% of the backend roadmap. Frontend UI is ~90% complete; backend core
business logic exists but is still a development MVP, not production-ready.

## 6. Known unresolved issues (as of Step 2)

- **Frontend/backend contract gaps still open (Step 3):** `PUT /me/settings` echoes without
  saving; `PATCH /me` ignores `email`/`avatar`/verification flags; `DELETE /me` only
  deactivates and there is no data export; `POST /auth/otp/*`, `/auth/password/reset`,
  `/me/verification/phone*` return honest 501; frontend invents `group:`/`org:` chat IDs and
  expects `kind="group"`/`"direct"` while backend uses integer IDs and `"private"/"pool"`;
  `unread` is hard-coded 0; `POST /support/disputes` is missing; quotes are not shown in the
  UI; frontend has no WebSocket/polling client; `Expired` status is ignored by the frontend;
  frontend does not send `consent` on join (backend currently defaults `True`).
- **Backend safety/scale (Steps 3–6):** join/leave lack `SELECT ... FOR UPDATE` row locking;
  no rate limiting, login lockouts or token revocation; uploads are stored locally (needs
  S3/R2 for multi-instance production); no DB-backed real-time fan-out (`LISTEN/NOTIFY` or
  polling); DB driver for PostgreSQL/TiDB not installed in local venv (listed in requirements).
- **Frontend issues (do not modify without approval):** `js/main.js:10` registers `'sw.js'`
  while the file is `js/sw.js` (offline SW broken); `js/config.js` hardcodes localhost and
  is cached by SW; `sel.estPrice` chooses tier by `goal` rather than current demand;
  `sel.status` ignores `Expired`; `js/pages/post.js` sets edit-form `qty` to total pool qty.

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
- Never commit `.env`, `*.db`, `uploads/`, keys or secrets. Do not push or deploy without
  explicit approval.

## 8. Rules for AI assistants working here

1. Work **one step at a time**; stop after the requested step and report exact changes and
   test results. No commits, pushes or deploys without permission.
2. **Do not modify frontend files** unless explicitly asked. Treat `README.md:58-85` and
   `js/data.js` as the API contract; adapt the backend to it.
3. Add Alembic migrations for every schema change; never edit the real `backend/bulkpool.db`
   directly or use `create_all()` at startup.
4. Write behavioral `pytest` tests (real request formats, authorization, persistence,
   error messages) and run the full suite after each step.
5. Never fake success or leave unfinished features disguised as complete — explicit 501 is
   acceptable, silent no-ops are not.
6. Update `context.md`, `IMPLEMENTATION_PLAN.md` and `PROGRESS.md` after every meaningful step.
