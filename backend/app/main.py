import os
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from .database import Base, engine
from .routers import auth, profile, pools, quotes, messages

Base.metadata.create_all(bind=engine)
app=FastAPI(title="BulkPool API",version="0.2.0",
            description="BulkPool coordination API: accounts, pools, quotes and messaging.")
origins=[x.strip() for x in os.getenv("CORS_ORIGINS","http://localhost:5500,http://127.0.0.1:5500,https://bulkpool.vercel.app").split(",") if x.strip()]
app.add_middleware(CORSMiddleware,allow_origins=origins,allow_credentials=True,allow_methods=["*"],allow_headers=["*"])
app.include_router(auth.router)
app.include_router(profile.router)
app.include_router(pools.router)
app.include_router(quotes.router)
app.include_router(messages.router)

@app.get("/")
def home():
    return {"message":"Welcome to BulkPool API","status":"running"}

@app.get("/health")
def health():
    return {"status":"healthy","service":"BulkPool API"}

@app.get("/support/disputes")
def support_status():
    return {"message":"Support dispute submission is not implemented yet"}
