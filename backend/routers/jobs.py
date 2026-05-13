from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from models.database import get_db
from models.domain import JobRecord
from models.schemas import JobResponse
from typing import List

router = APIRouter()

@router.get("/", response_model=List[JobResponse])
async def get_jobs(limit: int = 50, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(JobRecord).order_by(JobRecord.id.desc()).limit(limit))
    jobs = result.scalars().all()
    return jobs

<<<<<<< HEAD
=======
@router.get("/queue", response_model=List[JobResponse])
async def get_priority_queue(db: AsyncSession = Depends(get_db)):
    """Returns queued jobs sorted by priority (highest first).
    
    This endpoint exposes the current state of the priority queue,
    showing which jobs will be dequeued next.
    """
    result = await db.execute(
        select(JobRecord)
        .where(JobRecord.status == "queued")
        .order_by(JobRecord.priority.desc(), JobRecord.created_at.asc())
    )
    jobs = result.scalars().all()
    return jobs

>>>>>>> 9e8906b (Initial commit for Jenkins Intelligence Engine)
@router.get("/{job_id}", response_model=JobResponse)
async def get_job(job_id: int, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(JobRecord).where(JobRecord.id == job_id))
    job = result.scalars().first()
    return job
