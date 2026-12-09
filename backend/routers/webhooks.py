from fastapi import APIRouter, Depends, Header, HTTPException, Request
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession
from models.database import get_db
from models.domain import JobRecord
from models.schemas import JobCreate, JobResponse, WebhookPayload
from services.priority import PriorityCalculator
from services.priority import REPO_CONFIG
import hmac
import hashlib
import json
from core.config import settings
from typing import Any, Dict, List
import logging

from services.ci_analysis import FAILED_RUN_CONCLUSIONS, get_or_create_run, run_fields

logger = logging.getLogger(__name__)

router = APIRouter()

def verify_signature(payload_body: bytes, secret_token: str, signature_header: str | None) -> None:
    """Check GitHub's X-Hub-Signature-256 header (HMAC-SHA256 of the raw body)."""
    if not signature_header:
        raise HTTPException(status_code=403, detail="x-hub-signature-256 header is missing!")
    hash_object = hmac.new(secret_token.encode('utf-8'), msg=payload_body, digestmod=hashlib.sha256)
    expected_signature = "sha256=" + hash_object.hexdigest()
    if not hmac.compare_digest(expected_signature, signature_header):
        raise HTTPException(status_code=403, detail="Request signatures didn't match!")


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

@router.post("/trigger", response_model=JobResponse)
async def trigger_job(
    request: Request,
    job: JobCreate,
    x_hub_signature_256: str = Header(None),
    db: AsyncSession = Depends(get_db)
):
    # Internal endpoint used by the simulator and for manual testing on localhost.
    # Real GitHub deliveries go to /github, which verifies the HMAC signature.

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

    new_job = JobRecord(
        job_name=job.job_name,
        language=job.language,
        status="queued",
        stage="pending",
        priority=priority,
        repo_name=repo_name,
        branch=branch,
        commit_hash=job.commit_hash,
        files_changed=files_changed,
    )
    db.add(new_job)
    await db.commit()
    await db.refresh(new_job)
    
    # The celery worker will pick up 'queued' jobs from the DB sorted by priority.
    
    return new_job


def enqueue_ci_run_analysis(ci_run_id: int) -> None:
    """Hand a stored run to Celery. Tests replace this to stay offline."""
    from tasks.ci_runs import analyse_ci_run_task
    analyse_ci_run_task.delay(ci_run_id)


async def _handle_workflow_run(payload: Dict[str, Any], delivery_id: str | None, db: AsyncSession) -> JSONResponse:
    """Store a failed workflow run and queue its analysis. Never waits on GitHub or the LLM."""
    workflow_run = payload.get("workflow_run") or {}
    action = payload.get("action")
    conclusion = workflow_run.get("conclusion")
    if action != "completed" or conclusion not in FAILED_RUN_CONCLUSIONS:
        return JSONResponse(
            status_code=200,
            content={"status": "ignored", "reason": f"action={action} conclusion={conclusion}"},
        )

    repo_full_name = (payload.get("repository") or {}).get("full_name")
    if not repo_full_name or "id" not in workflow_run:
        raise HTTPException(status_code=400, detail="workflow_run payload is missing repository or run id")

    run, created = await get_or_create_run(db, run_fields(workflow_run, repo_full_name), delivery_id)
    if not created:
        # Redelivery (same X-GitHub-Delivery) or the same run attempt again.
        # Re-queue only if nothing has picked it up yet; the task's atomic
        # claim makes a double enqueue harmless anyway.
        if run.status == "received":
            try:
                enqueue_ci_run_analysis(run.id)
            except Exception:
                logger.exception("Could not enqueue analysis for CI run %s", run.id)
        return JSONResponse(status_code=200, content={"status": "duplicate", "ci_run_id": run.id, "run_status": run.status})

    try:
        enqueue_ci_run_analysis(run.id)
    except Exception:
        # The row stays "received"; a redelivery or the backfill CLI can pick it up.
        logger.exception("Could not enqueue analysis for CI run %s", run.id)
    return JSONResponse(status_code=202, content={"status": "accepted", "ci_run_id": run.id})


@router.post("/github", response_model=JobResponse)
async def github_webhook(
    request: Request,
    x_github_event: str = Header(default=""),
    x_hub_signature_256: str | None = Header(default=None),
    x_github_delivery: str | None = Header(default=None),
    db: AsyncSession = Depends(get_db)
):
    """Handle incoming real GitHub webhooks.

    Requests that carry an X-GitHub-Event header must be signed with
    WEBHOOK_SECRET (HMAC-SHA256). The simplified internal payload format
    used by the local simulator is accepted without a signature.

    ping: 200. push: creates a job. workflow_run completed with failure or
    timed_out: stores a CIRun and returns 202. Anything else: 200, ignored.
    """
    body = await request.body()
    if x_github_event:
        if not settings.WEBHOOK_SECRET:
            raise HTTPException(status_code=503, detail="WEBHOOK_SECRET is not configured")
        verify_signature(body, settings.WEBHOOK_SECRET, x_hub_signature_256)
    try:
        payload = json.loads(body or b"{}")
    except json.JSONDecodeError:
        raise HTTPException(status_code=400, detail="Body is not valid JSON")

    if x_github_event == "ping":
        return JSONResponse(status_code=200, content={"ok": True})
    if x_github_event == "workflow_run":
        return await _handle_workflow_run(payload, x_github_delivery, db)
    if x_github_event and x_github_event != "push":
        return JSONResponse(status_code=200, content={"status": "ignored", "reason": f"event={x_github_event}"})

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
