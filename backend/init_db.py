import asyncio
import uuid

from models.database import Base, SessionLocal, engine
from models.domain import WorkerNode


async def init_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    
    async with SessionLocal() as db:
        # Check if workers exist
        from sqlalchemy.future import select
        result = await db.execute(select(WorkerNode))
        if not result.scalars().first():
            workers = [
                WorkerNode(id=str(uuid.uuid4()), name="Node-Alpha", specialization="python", cpu_load=10, memory_load=15),
                WorkerNode(id=str(uuid.uuid4()), name="Node-Beta", specialization="javascript", cpu_load=12, memory_load=18),
                WorkerNode(id=str(uuid.uuid4()), name="Node-Gamma", specialization="go", cpu_load=8, memory_load=12),
                WorkerNode(id=str(uuid.uuid4()), name="Node-Delta", specialization="java", cpu_load=15, memory_load=20),
            ]
            db.add_all(workers)
            await db.commit()
            print("Added 4 worker nodes to DB.")
        else:
            print("Workers already exist in DB.")

if __name__ == "__main__":
    asyncio.run(init_db())
