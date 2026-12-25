# BulkPool — Project Context (for humans and AI assistants)

> **Checkpoint: end of Phase 3** (2026-12-25). Backend core functionality is complete across
> assigned Tasks 1, 2, 4 and 6: persistent profile/settings, disputes, honest consent,
> concurrency-safe joins, frontend-compatible conversations with real unread counts, and
> validated/expiry-aware quotes. No commits, pushes or deployments have been made.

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
  app/services/           # accounts, pools, conversations, quotes (business logic)
  app/routers/            # auth, profile, pools, quotes, messages, support (thin HTTP layer)
  app/main.py             # FastAPI app, CORS, string-detail 422 handler, /health
  alembic/                # 0001_initial, 0002_pool_details, 0003_phase3_contract
  tests/                  # pytest + TestClient, isolated temp SQLite DB (never touches real DB)
  .env.example, .env (git-ignored), pytest.ini, requirements.txt, README_BACKEND.md
```

**Architecture decisions:** FastAPI + sync SQLAlchemy 2.0 + Pydantic v2 + Alembic + pytest.
Sync endpoints run in FastAPI's thread pool and work identically on SQLite (dev/tests) and
PostgreSQL/TiDB (production) via a DB driver; only WebSocket handlers are `async`. Secrets
and config come only from environment / git-ignored `backend/.env`; `SECRET_KEY` has no
default and must be >= 32 chars. `Base.metadata.create_all()` is removed from startup —
schema changes go through Alembic. Concurrency-safe pool demand changes use
`SELECT ... FOR UPDATE` on PostgreSQL/TiDB plus a per-pool process lock for SQLite.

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
| **Step 0 — Foundation & safety net** | Env config, no default secret, Alembic baseline, pytest harness | ✅ Done |
| **Step 2 — Pool API contract** | Multipart `POST/PATCH /pools`, persist all fields/tiers/attachments, safe files, tests | ✅ Done |
| **Phase 3 — Core contract completion** | Persistent settings/email/avatar, disputes, honest consent, concurrency-safe joins, logical conversation IDs + unread/read tracking, quote validation/expiry/pricing | ✅ Done |
| **Phase 4 — Auth & platform services** | Email OTP/magic links, password reset, phone OTP, rate limits/lockouts, refresh/revocation, real deletion + export, matching, geocoding/spatial search, S3/R2 uploads, notifications & job queue | ⬜ Next |
| **Phase 5 — Production hardening & deploy** | Quote UI/frontend WS client (with approval), events/audit, structlog, CI, backups, uptime monitoring, HTTPS deploy | ⬜ Not started |

**Overall:** backend core across your four assigned tasks is functionally complete locally
(24 automated tests); production hardening, external providers and deployment remain.
Frontend UI is ~90% complete.

## 6. Known unresolved issues (as of Phase 3)

- **Honest 501 (Phase 4):** `/auth/otp/*`, `/auth/password/reset`,
  `/me/verification/phone*` are not configured; `DELETE /me` is soft deactivation (not
  permanent erasure) and there is no `GET /me/export`; no rate limits/lockouts or refresh/
  revocation; `SECRET_KEY` must come from env (local git-ignored `.env` exists).
- **Production scale (Phase 4/5):** uploads use local disk (move to S3/R2 for multiple
  instances); WebSocket broadcast is in-memory (needs `LISTEN/NOTIFY` or DB polling for
  multi-process); muted/archived flags are client-only; PostgreSQL/TiDB driver listed in
  requirements is not installed in the local SQLite venv; no DB-backed real-time fan-out.
- **Frontend gaps (do not modify without approval):** frontend does not send `consent` on
  join (backend records `False` rather than faking consent), does not call `/quotes`, has
  no WebSocket/polling client, ignores `Expired`, caches `config.js` via a broken SW
  (`js/main.js:10` registers `'sw.js'` while file is `js/sw.js`), and `sel.estPrice` uses
  `goal` rather than current demand.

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
