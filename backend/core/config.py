import os
from pydantic_settings import BaseSettings
<<<<<<< HEAD

class Settings(BaseSettings):
=======
from pydantic import ConfigDict

class Settings(BaseSettings):
    model_config = ConfigDict(env_file=".env", extra="ignore")

>>>>>>> 9e8906b (Initial commit for Jenkins Intelligence Engine)
    PROJECT_NAME: str = "Jenkins Log Intelligence Engine"
    GROQ_API_KEY: str = os.getenv("GROQ_API_KEY", "")
    ANTHROPIC_API_KEY: str = os.getenv("ANTHROPIC_API_KEY", "")
    REDIS_URL: str = os.getenv("REDIS_URL", "sqla+sqlite:///celery_broker.sqlite")
    CELERY_RESULT_BACKEND: str = os.getenv("CELERY_RESULT_BACKEND", "db+sqlite:///celery_results.sqlite")
    DATABASE_URL: str = os.getenv("DATABASE_URL", "sqlite+aiosqlite:///./jenkins_logs.db")
<<<<<<< HEAD
    
    class Config:
        env_file = ".env"
=======
>>>>>>> 9e8906b (Initial commit for Jenkins Intelligence Engine)

settings = Settings()
