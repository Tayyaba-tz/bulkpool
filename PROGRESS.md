# BulkPool Progress Log

Branch: `backend-development`. No commits, pushes or deployments made.
Real `backend/bulkpool.db` preserved byte-for-byte throughout:
SHA-256 `54fe6c79848cdb396d8fff149687efde0a116d68ccd626984ec0effa864c1134`
(8 original tables, 0 rows; not stamped or modified).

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

## Remaining issues (next steps, not implemented)
1. **Step 3 contract gaps:** `/me/settings` does not persist; `PATCH /me` ignores
   `email`/`avatar`/verification; `DELETE /me` only deactivates and no data export;
   `consent` not sent by frontend; `group:`/`org:` chat IDs and `kind` mismatch;
   `unread` hard-coded 0; `POST /support/disputes` missing; quotes not shown in UI;
   frontend WebSocket/polling missing; `Expired` ignored in frontend; quote expiry unchecked.
2. **Step 4/6 security & scale:** no row locking on concurrent joins (`FOR UPDATE`),
   rate limits/lockouts, refresh/revocation, S3/R2 storage for multi-instance production,
   DB-backed real-time fan-out, CI/backups/monitoring.
3. **Frontend (do not modify without approval):** `js/main.js:10` SW path `'sw.js'` vs
   `js/sw.js`; hardcoded localhost `apiBase`; `sel.estPrice` uses `goal` not demand;
   `js/config.js` cached by service worker.

## Next step (awaiting approval)
**Step 3 — Remaining contract gaps** (settings/profile honesty, consent, conversation
IDs/unread, support disputes, quote expiry), with tests. Stop after Step 3.
