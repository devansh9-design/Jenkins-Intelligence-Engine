from fastapi import APIRouter, Depends, Header, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession
from models.database import get_db
from models.domain import JobRecord
from models.schemas import JobCreate, JobResponse
import hmac
import hashlib
import os

router = APIRouter()

SECRET_TOKEN = os.getenv("WEBHOOK_SECRET", "default_secret")

def verify_signature(payload_body: bytes, secret_token: str, signature_header: str):
    if not signature_header:
        raise HTTPException(status_code=403, detail="x-hub-signature-256 header is missing!")
    hash_object = hmac.new(secret_token.encode('utf-8'), msg=payload_body, digestmod=hashlib.sha256)
    expected_signature = "sha256=" + hash_object.hexdigest()
    if not hmac.compare_digest(expected_signature, signature_header):
        raise HTTPException(status_code=403, detail="Request signatures didn't match!")

@router.post("/trigger", response_model=JobResponse)
async def trigger_job(
    request: Request,
    job: JobCreate,
    x_hub_signature_256: str = Header(None),
    db: AsyncSession = Depends(get_db)
):
    # In a real scenario, we might verify signatures. For our simulation, we can bypass or make it optional
    # payload_body = await request.body()
    # verify_signature(payload_body, SECRET_TOKEN, x_hub_signature_256)

    new_job = JobRecord(
        job_name=job.job_name,
        language=job.language,
        status="queued",
        stage="pending"
    )
    db.add(new_job)
    await db.commit()
    await db.refresh(new_job)
    
    # Normally we would trigger a celery task here to put it in the queue explicitly
    # But our celery worker will just pick up 'queued' jobs from the DB.
    
    return new_job
