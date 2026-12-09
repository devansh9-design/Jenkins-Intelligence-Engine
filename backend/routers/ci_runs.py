from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload

from models.database import get_db
from models.domain import CIFailedJob, CIRun
from models.schemas import CIRunDetail, CIRunResponse

router = APIRouter()


@router.get("", response_model=List[CIRunResponse])
async def list_ci_runs(
    limit: int = Query(50, ge=1, le=200),
    repo: Optional[str] = None,
    tag: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
):
    """Real failed GitHub Actions runs, newest first (failed jobs without log excerpts)."""
    query = select(CIRun).options(selectinload(CIRun.failed_jobs))
    if repo:
        query = query.where(CIRun.repo_full_name == repo)
    if tag:
        query = query.where(CIRun.id.in_(select(CIFailedJob.ci_run_id).where(CIFailedJob.failure_tag == tag)))
    result = await db.execute(query.order_by(CIRun.received_at.desc(), CIRun.id.desc()).limit(limit))
    return result.scalars().all()


@router.get("/{ci_run_id}", response_model=CIRunDetail)
async def get_ci_run(ci_run_id: int, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(CIRun).options(selectinload(CIRun.failed_jobs)).where(CIRun.id == ci_run_id)
    )
    run = result.scalars().first()
    if run is None:
        raise HTTPException(status_code=404, detail="CI run not found")
    return run
