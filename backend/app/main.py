from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from .core.config import settings
from .routers import auth, profile, pools, quotes, messages

app=FastAPI(title="BulkPool API",version="0.2.0",
            description="BulkPool coordination API: accounts, pools, quotes and messaging.")
app.add_middleware(CORSMiddleware,allow_origins=list(settings.cors_origins),allow_credentials=True,allow_methods=["*"],allow_headers=["*"])
app.include_router(auth.router)
app.include_router(profile.router)
app.include_router(pools.router)
app.include_router(quotes.router)
app.include_router(messages.router)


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

@app.get("/support/disputes")
def support_status():
    return {"message":"Support dispute submission is not implemented yet"}
