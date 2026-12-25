# BulkPool backend

## Run locally (Python 3.12+, PostgreSQL)

    cd backend
    python -m venv .venv
    source .venv/bin/activate        # Windows: .venv\Scripts\activate
    pip install -r requirements-dev.txt
    cp .env.example .env             # then set DATABASE_URL
    alembic upgrade head
    uvicorn app.main:create_app --factory --reload --no-access-log

Health check: http://localhost:8000/v1/health

## Tests

Create an empty `bulkpool_test` database (the tests wipe its tables), then:

    pytest
    ruff check .

Set `TEST_DATABASE_URL` if yours is not `postgres:postgres@localhost:5432`.

## Migrations

    alembic revision -m "add users"   # then write upgrade() and downgrade()
    alembic upgrade head

## Weekly backups

Add two repository secrets (Settings, Secrets and variables, Actions):
`DATABASE_URL` (the direct, non-pooled connection string) and `BACKUP_PASSPHRASE`
(long and random, also stored outside GitHub). The dump is encrypted and kept 90 days.
Scheduled workflows run only once the file is on the default branch.

Restore:

    gpg --output backup.dump --decrypt backup.dump.gpg
    # needs pg_restore 18 or newer
    pg_restore --no-owner --dbname "$TARGET_DATABASE_URL" backup.dump

## Not built yet (needs other features first)

| Item | Waits for |
|---|---|
| Events for sign-up, activation, activity, orders, time to MOQ | users, pools, orders |
| Content reporting and moderation | users, roles, pools, messages |
| `/v1/counters` (orders, unread) | authentication, orders, messages |

The frontend stays in demo mode (`apiBase: ''`): setting it now would break it,
because the endpoints it calls do not exist yet.
