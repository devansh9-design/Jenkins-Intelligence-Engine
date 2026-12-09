
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from models.database import get_db
from models.domain import WorkerNode
from models.schemas import WorkerResponse

router = APIRouter()

@router.get("/", response_model=list[WorkerResponse])
async def get_workers(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(WorkerNode))
    workers = result.scalars().all()
    return workers
