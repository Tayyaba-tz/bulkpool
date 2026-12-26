from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from .core import config
from .core.config import settings
from .core.logs import setup_logging
from .routers import auth, profile, pools, quotes, messages, support, events, uploads
from .services.realtime import EventHub


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_logging()
    hub = EventHub()
    app.state.event_hub = hub
    await hub.broadcaster.start()
    try:
        yield
    finally:
        await hub.broadcaster.stop()
        app.state.event_hub = None


app=FastAPI(title="BulkPool API",version="0.2.0",
            description="BulkPool coordination API: accounts, pools, quotes and messaging.",
            lifespan=lifespan)
app.add_middleware(CORSMiddleware,allow_origins=list(settings.cors_origins),allow_credentials=True,allow_methods=["*"],allow_headers=["*"],max_age=600)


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


app.include_router(auth.router)
app.include_router(profile.router)
app.include_router(pools.router)
app.include_router(quotes.router)
app.include_router(messages.router)
app.include_router(support.router)
app.include_router(events.router)
app.include_router(uploads.router)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    """Return a single readable message so the frontend can show it directly."""
    first = exc.errors()[0]
    return JSONResponse(status_code=422, content={"detail": first["msg"]})


@app.get("/")
def home():
    return {"message":"Welcome to BulkPool API","status":"running"}

@app.get("/health")
def health():
    return {"status":"healthy","service":"BulkPool API"}
