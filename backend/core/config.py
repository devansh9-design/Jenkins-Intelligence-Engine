import os

from pydantic import ConfigDict
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    model_config = ConfigDict(env_file=".env", extra="ignore")

    DASHBOARD_MODE: str = "local"
    DASHBOARD_ORIGIN: str = "http://localhost:5173"
    GITHUB_APP_SLUG: str = ""
    GITHUB_CLIENT_ID: str = ""
    GITHUB_CLIENT_SECRET: str = ""
    DASHBOARD_KEY: str = ""

    PROJECT_NAME: str = "Jenkins Log Intelligence Engine"
    GROQ_API_KEY: str = os.getenv("GROQ_API_KEY", "")
    REDIS_URL: str = os.getenv("REDIS_URL", "sqla+sqlite:///celery_broker.sqlite")
    CELERY_RESULT_BACKEND: str = os.getenv("CELERY_RESULT_BACKEND", "db+sqlite:///celery_results.sqlite")
    WEBHOOK_SECRET: str = os.getenv("WEBHOOK_SECRET", "")
    GROQ_MODEL: str = os.getenv("GROQ_MODEL", "llama-3.1-8b-instant")
    # Free fallback: a local Ollama server (https://ollama.com). Empty URL disables it.
    OLLAMA_URL: str = "http://localhost:11434"
    OLLAMA_MODEL: str = "llama3.2:3b"
    DATABASE_URL: str = os.getenv("DATABASE_URL", "sqlite+aiosqlite:///./jenkins_logs.db")

    # Real GitHub Actions analysis (Phase 1).
    # Fine-grained PAT with "Actions: read" on the repos you want analysed.
    GITHUB_TOKEN: str = ""
    GITHUB_API_URL: str = "https://api.github.com"
    # When true, Celery beat invents git pushes for the simulator dashboard.
    SIMULATION_MODE: bool = False

settings = Settings()
