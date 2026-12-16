from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

import models.domain  # noqa: F401  (registers every table on Base.metadata)
from core.config import settings
from models.database import Base, engine
from routers import account, ci_runs, jobs, webhooks, workers


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Create tables on startup (replaces the deprecated @app.on_event("startup"))."""
    async with engine.begin() as conn:
        # Create all tables (in a real app, use alembic migrations)
        await conn.run_sync(Base.metadata.create_all)
    if settings.DASHBOARD_MODE == "github":
        from services.release_check import check_release

        await check_release()
    yield


def create_app():
    account.validate_config()
    app = FastAPI(title=settings.PROJECT_NAME, lifespan=lifespan)
    if settings.DASHBOARD_MODE == "github":
        # The shared local simulator and historical log database are not tenant-scoped.
        app.include_router(account.router, prefix=account.PREFIX, tags=["GitHub account"])

        @app.middleware("http")
        async def no_cache(request, call_next):
            response = await call_next(request)
            response.headers["Cache-Control"] = "private, no-store"
            response.headers["Referrer-Policy"] = "no-referrer"
            return response
    else:
        app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
        app.include_router(webhooks.router, prefix="/api/v1/webhooks", tags=["Webhooks"])
        app.include_router(jobs.router, prefix="/api/v1/jobs", tags=["Jobs"])
        app.include_router(workers.router, prefix="/api/v1/workers", tags=["Workers"])
        app.include_router(ci_runs.router, prefix="/api/v1/ci-runs", tags=["CI runs"])

    @app.get("/api/v1/status")
    def get_status():
        return {"simulation_mode": settings.SIMULATION_MODE}

    if settings.DASHBOARD_MODE == "local":
        @app.get("/")
        def read_root():
            return {"message": f"Welcome to {settings.PROJECT_NAME}"}

    return app


app = create_app()
