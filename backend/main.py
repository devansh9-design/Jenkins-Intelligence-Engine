from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from core.config import settings
from models.database import engine, Base
import routers.webhooks as webhooks
import routers.jobs as jobs
import routers.workers as workers
import routers.ci_runs as ci_runs
import models.domain  # noqa: F401  (registers every table on Base.metadata)

app = FastAPI(title=settings.PROJECT_NAME)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.on_event("startup")
async def startup_db_client():
    async with engine.begin() as conn:
        # Create all tables (in a real app, use alembic migrations)
        await conn.run_sync(Base.metadata.create_all)

app.include_router(webhooks.router, prefix="/api/v1/webhooks", tags=["Webhooks"])
app.include_router(jobs.router, prefix="/api/v1/jobs", tags=["Jobs"])
app.include_router(workers.router, prefix="/api/v1/workers", tags=["Workers"])
app.include_router(ci_runs.router, prefix="/api/v1/ci-runs", tags=["CI runs"])

@app.get("/api/v1/status")
def get_status():
    """Runtime flags the dashboard needs (e.g. to show the SIMULATION MODE badge)."""
    return {"simulation_mode": settings.SIMULATION_MODE}

@app.get("/")
def read_root():
    return {"message": f"Welcome to {settings.PROJECT_NAME}"}
