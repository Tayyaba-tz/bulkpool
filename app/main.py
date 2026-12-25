import asyncio
import time
import uuid
from contextlib import asynccontextmanager

import structlog
from fastapi import APIRouter, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import get_settings
from app.db import create_pool
from app.logs import setup_logging

log = structlog.get_logger()
router = APIRouter(prefix="/v1")


# HEAD is included because free uptime monitors often use it.
@router.api_route("/health", methods=["GET", "HEAD"])
async def health(request: Request):
    try:
        async with asyncio.timeout(5):
            await request.app.state.pool.fetchval("SELECT 1")
    except Exception:
        log.exception("health.database_unreachable")
        return JSONResponse({"status": "error", "database": "down"}, status_code=503)
    return {"status": "ok", "database": "up"}


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.pool = await create_pool(get_settings().database_url)
    log.info("app.started")
    yield
    await app.state.pool.close()
    log.info("app.stopped")


def create_app() -> FastAPI:
    settings = get_settings()
    setup_logging(settings.log_level, settings.log_json)
    app = FastAPI(title="BulkPool API", lifespan=lifespan)

    @app.middleware("http")
    async def log_requests(request: Request, call_next):
        request_id = uuid.uuid4().hex
        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(request_id=request_id)
        start = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception:
            log.exception("request.failed", path=request.url.path)
            response = JSONResponse({"detail": "Something went wrong."}, status_code=500)
        # Path only: query strings can carry tokens or signed-URL secrets.
        log.info(
            "request",
            method=request.method,
            path=request.url.path,
            status=response.status_code,
            ms=round((time.perf_counter() - start) * 1000, 1),
        )
        response.headers["X-Request-ID"] = request_id
        return response

    # The frontend expects {"detail": "<string>"}; FastAPI's default here is a list.
    @app.exception_handler(RequestValidationError)
    async def invalid_request(request: Request, exc: RequestValidationError):
        first = exc.errors()[0]
        field = ".".join(str(p) for p in first["loc"][1:]) or "request"
        return JSONResponse({"detail": f"{field}: {first['msg']}"}, status_code=422)

    # Added last so it wraps everything, including 500 responses.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_methods=["*"],
        allow_headers=["Authorization", "Content-Type"],
    )
    app.include_router(router)
    return app
