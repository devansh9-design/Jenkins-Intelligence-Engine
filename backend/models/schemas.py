from pydantic import BaseModel, ConfigDict
from typing import Optional, Dict, Any, List
from datetime import datetime

class JobBase(BaseModel):
    job_name: str
    language: str

class JobCreate(JobBase):
    repo_name: Optional[str] = None
    branch: Optional[str] = None
    commit_hash: Optional[str] = None
    files_changed: Optional[int] = 0

class JobResponse(JobBase):
    id: int
    status: str
    stage: str
    log_output: Optional[str] = None
    failure_tag: Optional[str] = None
    ai_analysis: Optional[Dict[str, Any]] = None
    created_at: datetime
    updated_at: datetime
    worker_id: Optional[str] = None
    priority: int = 0
    repo_name: Optional[str] = None
    branch: Optional[str] = None
    commit_hash: Optional[str] = None
    files_changed: int = 0

    model_config = ConfigDict(from_attributes=True)

class WorkerResponse(BaseModel):
    id: str
    name: str
    specialization: str
    status: str
    current_job_id: Optional[int] = None
    cpu_load: int
    memory_load: int
    last_seen: datetime

    model_config = ConfigDict(from_attributes=True)

class WebhookPayload(BaseModel):
    event: str
    repo: str
    commit: str
    branch: str
    files_changed: Optional[int] = 1
    language: Optional[str] = "python"


class CIFailedJobSummary(BaseModel):
    """A failed job as shown in lists (no log excerpt, to keep polling cheap)."""

    id: int
    job_id: int
    job_name: Optional[str] = None
    failed_step: Optional[str] = None
    failure_tag: Optional[str] = None
    ai_analysis: Optional[Dict[str, Any]] = None
    log_bytes: Optional[int] = None
    html_url: Optional[str] = None
    error_message: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class CIFailedJobResponse(CIFailedJobSummary):
    log_excerpt: Optional[str] = None


class CIRunResponse(BaseModel):
    id: int
    repo_full_name: str
    run_id: int
    run_attempt: int
    workflow_name: Optional[str] = None
    head_branch: Optional[str] = None
    head_sha: Optional[str] = None
    html_url: Optional[str] = None
    event: Optional[str] = None
    conclusion: Optional[str] = None
    status: str
    error_message: Optional[str] = None
    received_at: datetime
    analysed_at: Optional[datetime] = None
    failed_jobs: List[CIFailedJobSummary] = []

    model_config = ConfigDict(from_attributes=True)


class CIRunDetail(CIRunResponse):
    failed_jobs: List[CIFailedJobResponse] = []
