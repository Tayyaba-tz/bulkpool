from fastapi import FastAPI

app = FastAPI(
    title="BulkPool API",
    description="Backend API for the BulkPool collective buying platform.",
    version="0.1.0",
)

@app.get("/")
async def home():
    return {
        "message": "Welcome to BulkPool API",
        "status": "running",
    }

@app.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "service": "BulkPool API",
    }
