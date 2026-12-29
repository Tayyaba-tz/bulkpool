import asyncio
import os
import threading
import time
import uuid
from contextlib import asynccontextmanager

import structlog
from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session
from .core import config
from .core.config import settings
from .core.logs import setup_logging
from .jobs.runner import run_forever
from .database import get_db
from . import models_engagement, models_map, models_matching  # noqa: F401 (register tables)
from .routers import auth, profile, pools, quotes, messages, support, events, uploads, tasks, matching, engagement, maps, account
from .services.realtime import EventHub


@asynccontextmanager
async def lifespan(app: FastAPI):
    hub = EventHub()
    app.state.event_hub = hub
    await hub.broadcaster.start()
    stop_jobs = threading.Event()
    jobs_thread = None
    if os.getenv("BACKGROUND_WORKER", "").strip().lower() in ("1", "true", "yes"):
        jobs_thread = threading.Thread(target=run_forever, args=(stop_jobs,), daemon=True)
        jobs_thread.start()
    try:
        yield
    finally:
        stop_jobs.set()
        if jobs_thread:
            await asyncio.to_thread(jobs_thread.join, 10)
        await hub.broadcaster.stop()
        app.state.event_hub = None


app=FastAPI(title="BulkPool API",version="0.2.0",
            description="BulkPool coordination API: accounts, pools, quotes and messaging.",
            lifespan=lifespan)
setup_logging()
log = structlog.get_logger()


def _is_https(request: Request) -> bool:
    """Trust X-Forwarded-Proto only when explicitly configured behind a TLS proxy."""
    if request.url.scheme == "https":
        return True
    if config.settings.trust_proxy_headers:
        return request.headers.get("x-forwarded-proto", "").split(",")[0].strip().lower() == "https"
    return False


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    if request.url.path.startswith(("/auth", "/me")):
        response.headers["Cache-Control"] = "no-store"
    if _is_https(request):
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    return response


@app.middleware("http")
async def log_requests(request: Request, call_next):
    structlog.contextvars.clear_contextvars()
    request_id = uuid.uuid4().hex
    structlog.contextvars.bind_contextvars(request_id=request_id)
    start = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        log.exception("request.failed", path=request.url.path)
        response = JSONResponse({"detail": "Something went wrong."}, status_code=500)
    # Path only: query strings carry the WebSocket token.
    log.info("request", method=request.method, path=request.url.path, status=response.status_code,
             ms=round((time.perf_counter() - start) * 1000, 1))
    response.headers["X-Request-ID"] = request_id
    return response


# Added last so CORS headers are also present on 500 responses.
app.add_middleware(CORSMiddleware,allow_origins=list(settings.cors_origins),allow_credentials=True,allow_methods=["*"],allow_headers=["*"],max_age=600)
app.include_router(auth.router)
app.include_router(profile.router)
app.include_router(pools.router)
app.include_router(quotes.router)
app.include_router(messages.router)
app.include_router(support.router)
app.include_router(uploads.router)
app.include_router(events.router)
app.include_router(tasks.router)
app.include_router(matching.router)
app.include_router(engagement.router)
app.include_router(maps.router)
app.include_router(account.router)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    """Return a single readable message so the frontend can show it directly."""
    first = exc.errors()[0]
    return JSONResponse(status_code=422, content={"detail": first["msg"]})


@app.get("/")
def home():
    return {"message":"Welcome to BulkPool API","status":"running"}

# HEAD is included because free uptime monitors often use it.
@app.api_route("/health", methods=["GET", "HEAD"])
def health(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        log.exception("health.database_unreachable")
        return JSONResponse({"status": "unhealthy", "service": "BulkPool API"}, status_code=503)
    return {"status": "healthy", "service": "BulkPool API"}
