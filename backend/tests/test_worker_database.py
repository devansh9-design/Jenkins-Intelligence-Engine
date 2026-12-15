import asyncio
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from sqlalchemy import text

from tasks.database import worker_session


def test_concurrent_worker_loops_have_independent_engines():
    ready = Barrier(2, timeout=5)

    async def check():
        async with worker_session() as session:
            engine = session.bind
            ready.wait()
            assert await session.scalar(text("SELECT 1")) == 1
        async with worker_session() as other:
            assert other.bind is engine
        await engine.dispose()
        return engine

    with ThreadPoolExecutor(max_workers=2) as pool:
        a, b = [pool.submit(asyncio.run, check()) for _ in range(2)]
        assert a.result(timeout=10) is not b.result(timeout=10)
