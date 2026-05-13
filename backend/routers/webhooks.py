from fastapi import APIRouter, Depends, Header, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession
from models.database import get_db
from models.domain import JobRecord
<<<<<<< HEAD
from models.schemas import JobCreate, JobResponse
import hmac
import hashlib
import os
=======
from models.schemas import JobCreate, JobResponse, WebhookPayload
from services.priority import PriorityCalculator
from services.priority import REPO_CONFIG
import hmac
import hashlib
import os
from typing import Any, Dict, List
>>>>>>> 9e8906b (Initial commit for Jenkins Intelligence Engine)

router = APIRouter()

SECRET_TOKEN = os.getenv("WEBHOOK_SECRET", "default_secret")

def verify_signature(payload_body: bytes, secret_token: str, signature_header: str):
    if not signature_header:
        raise HTTPException(status_code=403, detail="x-hub-signature-256 header is missing!")
    hash_object = hmac.new(secret_token.encode('utf-8'), msg=payload_body, digestmod=hashlib.sha256)
    expected_signature = "sha256=" + hash_object.hexdigest()
    if not hmac.compare_digest(expected_signature, signature_header):
        raise HTTPException(status_code=403, detail="Request signatures didn't match!")

<<<<<<< HEAD
=======

def _extract_branch_name(ref: str | None) -> str:
    if not ref:
        return "main"
    if ref.startswith("refs/heads/"):
        return ref.replace("refs/heads/", "", 1)
    return ref


def _count_files_changed(commits: List[Dict[str, Any]]) -> int:
    changed_files = set()
    for commit in commits:
        for key in ("added", "modified", "removed"):
            for filename in commit.get(key, []) or []:
                changed_files.add(filename)
    return max(len(changed_files), 1)

>>>>>>> 9e8906b (Initial commit for Jenkins Intelligence Engine)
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

<<<<<<< HEAD
=======
    # Calculate priority based on repo + branch metadata
    repo_name = job.repo_name or "unknown-repo"
    branch = job.branch or "main"
    files_changed = job.files_changed or 1

    priority = PriorityCalculator.calculate(
        repo_name=repo_name,
        branch=branch,
        files_changed=files_changed,
        consecutive_failures=0,  # External webhooks start with 0 streak
    )

>>>>>>> 9e8906b (Initial commit for Jenkins Intelligence Engine)
    new_job = JobRecord(
        job_name=job.job_name,
        language=job.language,
        status="queued",
<<<<<<< HEAD
        stage="pending"
=======
        stage="pending",
        priority=priority,
        repo_name=repo_name,
        branch=branch,
        commit_hash=job.commit_hash,
        files_changed=files_changed,
>>>>>>> 9e8906b (Initial commit for Jenkins Intelligence Engine)
    )
    db.add(new_job)
    await db.commit()
    await db.refresh(new_job)
    
<<<<<<< HEAD
    # Normally we would trigger a celery task here to put it in the queue explicitly
    # But our celery worker will just pick up 'queued' jobs from the DB.
    
    return new_job
=======
    # The celery worker will pick up 'queued' jobs from the DB sorted by priority.
    
    return new_job


@router.post("/github", response_model=JobResponse)
async def github_webhook(
    request: Request,
    x_github_event: str = Header(default=""),
    db: AsyncSession = Depends(get_db)
):
    """Handle incoming real GitHub push webhooks.

    Also accepts the simplified internal payload format for local simulation.
    """
    payload = await request.json()

    if x_github_event == "push" and "repository" in payload:
        repo_name = payload.get("repository", {}).get("name", "unknown-repo")
        branch = _extract_branch_name(payload.get("ref"))
        commit_hash = (payload.get("after") or "")[:7] or None
        commits = payload.get("commits", []) or []
        files_changed = _count_files_changed(commits)

        language = payload.get("repository", {}).get("language", None)
        if language:
            language = language.lower()
        else:
            language = REPO_CONFIG.get(repo_name, {}).get("language", "python")
    else:
        parsed = WebhookPayload.model_validate(payload)
        repo_name = parsed.repo
        branch = parsed.branch
        commit_hash = parsed.commit[:7] if parsed.commit else None
        files_changed = parsed.files_changed or 1
        language = parsed.language or "python"

    priority = PriorityCalculator.calculate(
        repo_name=repo_name,
        branch=branch,
        files_changed=files_changed,
        consecutive_failures=0,
    )

    new_job = JobRecord(
        job_name=f"{repo_name}/{branch}@{commit_hash or 'unknown'}",
        language=language,
        status="queued",
        stage="pending",
        priority=priority,
        repo_name=repo_name,
        branch=branch,
        commit_hash=commit_hash,
        files_changed=files_changed,
    )
    db.add(new_job)
    await db.commit()
    await db.refresh(new_job)

    return new_job
>>>>>>> 9e8906b (Initial commit for Jenkins Intelligence Engine)
