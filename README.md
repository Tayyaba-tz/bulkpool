# BulkPool

**Demand, together.** BulkPool is a group buying web app. People combine their demand for a product until the group reaches the supplier's **minimum order quantity (MOQ)**.

**Live site:** https://bulkpool.vercel.app

**Support:** 24l-0035@qu.edu.pk

## The problem

Suppliers often give better prices on large orders, but one person or small shop usually cannot order that much alone. BulkPool lets people with the same need find each other and order as a group.

## How it works

1. **Post a request** for a product, or join one that already exists.
2. **Grow the pool.** Everyone can see how close the group is to the MOQ.
3. **Review and decide.** Members compare supplier quotes and choose whether to go ahead.

No order is placed automatically, and no payments are processed in the app.

## Features

| Area | What you can do |
|---|---|
| Accounts | Sign up, log in, reset password, manage profile and settings, export data |
| Pools | Create, edit, join and leave pools, and add attachments |
| Quotes | Add and compare supplier quotes |
| Messaging | Chat with other members, with live updates |
| Map | See nearby pools and demand by area, and save your own areas |
| Matching | Find similar or duplicate pools and save searches |
| Engagement | Notifications, sharing, referrals, savings summary and recurring orders |
| Safety | Login limits, report content, admin review and support disputes |
| Offline | Installable web app with an offline page |

Some features need outside services. See [Current limits](#current-limits).

## Technology

- **Frontend:** HTML, CSS, JavaScript and MapLibre maps
- **Backend:** Python 3.12, FastAPI, SQLAlchemy and Alembic
- **Database:** PostgreSQL on Neon (SQLite for local use)
- **Hosting:** Vercel, with the website and API in one project
- **Testing:** pytest and GitHub Actions

## Project structure

```
index.html, js/, css/    Website
sw.js                    Offline support
backend/app/routers/     API endpoints
backend/app/services/    Main app logic
backend/alembic/         Database migrations
backend/tests/           Backend tests
tests/                   Browser tests
vercel.json              Deployment setup
.github/workflows/       Tests, backups and scheduled jobs
```

## Run it on your computer

You need Python 3.12 or newer and Git.

```powershell
git clone https://github.com/Tayyaba-tz/bulkpool.git
cd bulkpool\backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements-dev.txt
```

On macOS or Linux, activate with `source .venv/bin/activate`.

Create your settings file from the example (fill in real values; never commit it):

```powershell
copy .env.example .env
```

On macOS or Linux use `cp .env.example .env`. For local use, make sure at least these are set:

```dotenv
SECRET_KEY=replace-with-a-random-value-of-32-or-more-characters
DATABASE_URL=sqlite:///./bulkpool.db
EMAIL_PROVIDER=local
```

Then start the API:

```powershell
alembic upgrade head
uvicorn main:app --reload --no-access-log
```

In a second terminal, from the project folder:

```powershell
python -m http.server 5500
```

Open http://127.0.0.1:5500. The API documentation is at http://127.0.0.1:8000/docs.

With `EMAIL_PROVIDER=local`, emails are saved in `backend/.local_outbox` and are not sent.

## Deploy on Vercel

1. Import the repository into Vercel.
2. In **Settings > Build and Deployment**, set **Framework Preset** to **Services**.
3. Add these environment variables:

| Name | Value |
|---|---|
| `DATABASE_URL` | Neon connection string |
| `SECRET_KEY` | Random value, 32 or more characters |
| `APP_ENV` | `production` |
| `EMAIL_PROVIDER` | `none`, or `resend` to send real emails |
| `TRUST_PROXY_HEADERS` | `true` |
| `FRONTEND_URL` | Your site address |
| `CORS_ORIGINS` | Your site address |
| `PUBLIC_API_URL` | Your site address followed by `/api` |

4. Push to `main`. The build updates the database tables and deploys both parts.
5. Open `/api/health` on your site. It should show `healthy`.

Never commit `.env` files or share your database connection string.

## Optional services

- **Email:** set `EMAIL_PROVIDER=resend`, `RESEND_API_KEY` and `EMAIL_FROM`.
- **WhatsApp verification:** set `WHATSAPP_ACCESS_TOKEN` and `WHATSAPP_PHONE_NUMBER_ID`, and get an authentication message template approved by Meta.
- **File storage:** set `STORAGE_BACKEND=s3`, `S3_BUCKET`, `S3_REGION`, `S3_ENDPOINT_URL` (if not AWS), `AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY`.
- **Scheduled jobs:** set `CRON_SECRET` on Vercel. In GitHub secrets, add the same `CRON_SECRET` and set `API_URL` to your site address followed by `/api`.
- **Database backups:** add `DATABASE_URL` and `BACKUP_PASSPHRASE` to GitHub secrets.

## Tests

```powershell
cd backend
pytest -q
```

GitHub Actions runs the backend tests on both SQLite and PostgreSQL for every push.

## Current limits

- Real emails and WhatsApp codes work only after the services above are set up.
- File uploads on Vercel need S3-compatible storage.
- Alerts and email summaries need scheduled jobs to be set up.
- BulkPool coordinates group demand only. It does not handle payment or delivery.

## Support

Questions or problems with the app: **24l-0035@qu.edu.pk** — or use **Get Help / Dispute** inside the app.

## Contributors

- [Tayyaba-tz](https://github.com/Tayyaba-tz)
- [kashaf-ul-khair1](https://github.com/kashaf-ul-khair1)
- [MA960](https://github.com/MA960)
