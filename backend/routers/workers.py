from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from models.database import get_db
from models.domain import WorkerNode
from models.schemas import WorkerResponse
from typing import List

router = APIRouter()

@router.get("/", response_model=List[WorkerResponse])
async def get_workers(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(WorkerNode))
    workers = result.scalars().all()
    return workers
