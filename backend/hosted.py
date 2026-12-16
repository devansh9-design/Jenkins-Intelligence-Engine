"""Serve public workflows or the configured GitHub dashboard on one origin."""
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from core.config import settings

if settings.DASHBOARD_MODE == "github":
    from main import app
elif settings.DASHBOARD_MODE == "public":
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    @app.get("/api/v1/status")
    def status():
        return {"mode": "public"}
else:
    raise RuntimeError("Hosted dashboard requires DASHBOARD_MODE=public or github")

app.mount("/", StaticFiles(directory=Path(__file__).resolve().parents[1] / "frontend/dist", html=True))
