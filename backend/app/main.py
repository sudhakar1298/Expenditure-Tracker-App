from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.core.config import settings
from app.core.device_auth import require_paired_device
from app.api.v1.router import api_router
from contextlib import asynccontextmanager
from app.core.databricks_store import databricks_store


@asynccontextmanager
async def lifespan(app):
    try:
        yield
    finally:
        if databricks_store._writer:
            databricks_store._writer.client.close()

app = FastAPI(
    lifespan=lifespan,
    title=settings.PROJECT_NAME,
    openapi_url=f"{settings.API_V1_STR}/openapi.json"
)

# Enable CORS for Next.js web dashboard and Android local testing
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router, prefix=settings.API_V1_STR)


@app.get("/api/v1/databricks/status")
def databricks_status(_device_id: str | None = Depends(require_paired_device)):
    databricks_store.healthcheck()
    return {"enabled": True, "primary_store": "databricks", "healthy": True}

@app.get("/")
def root():
    return {
        "message": "Welcome to GPay Expense Tracker API",
        "docs": "/docs",
        "version": "1.0.0"
    }


@app.get("/health", include_in_schema=False)
def health():
    """Render readiness check that also proves Databricks is reachable."""
    databricks_store.healthcheck()
    return {"status": "ok"}
