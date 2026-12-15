"""Keep Celery database engines local to the event loop that owns them."""
import asyncio
from threading import local

from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from core.config import settings

_state = local()


def worker_session() -> AsyncSession:
    # run_async reuses one loop per worker thread. Sharing even a new engine
    # across those loops races during dialect initialization on first connect.
    loop = asyncio.get_running_loop()
    if getattr(_state, "loop", None) is not loop:
        _state.engine = create_async_engine(settings.DATABASE_URL)
        _state.loop = loop
    return AsyncSession(_state.engine, expire_on_commit=False)
