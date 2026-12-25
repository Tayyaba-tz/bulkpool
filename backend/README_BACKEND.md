# BulkPool backend starter

## Install (Windows PowerShell)
From the `backend` directory, with `.venv` activated:

```powershell
python -m pip install -r requirements.txt
Copy-Item .env.example .env
python -m uvicorn main:app --reload
```

Open http://127.0.0.1:8000/docs

## Implemented local MVP
- Signup/login with Argon2 password hashing and JWT bearer tokens
- GET/PATCH/DELETE `/me`
- Create/list/get/edit pools
- Join/update membership and leave before MOQ
- Server-side MOQ status and order listing
- Supplier quote tiers and landed unit-price estimate
- Conversations, member checks, messages, read position and WebSocket broadcast

## Important limitations
- SQLite is the local default. Set `DATABASE_URL` for PostgreSQL before deployment.
- Email OTP, password reset, phone OTP, account export, secure file uploads, persistent refresh/revocation, login lockouts, support ticket workflow and robust WebSocket authentication are not implemented.
- WebSocket endpoint is `/ws/conversations/{conversation_id}?token=JWT`.
- Pool creation currently creates an initial membership of one unit for the owner; adjust quantity through join endpoint.
- This is a development MVP, not production-ready. Review and test before deployment.
- Never commit `.env`, database files, or secrets.
