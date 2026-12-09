from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict


class JobBase(BaseModel):
    job_name: str
    language: str

class JobCreate(JobBase):
    repo_name: str | None = None
    branch: str | None = None
    commit_hash: str | None = None
    files_changed: int | None = 0

class JobResponse(JobBase):
    id: int
    status: str
    stage: str
    log_output: str | None = None
    failure_tag: str | None = None
    ai_analysis: dict[str, Any] | None = None
    created_at: datetime
    updated_at: datetime
    worker_id: str | None = None
    priority: int = 0
    repo_name: str | None = None
    branch: str | None = None
    commit_hash: str | None = None
    files_changed: int = 0

    model_config = ConfigDict(from_attributes=True)

class WorkerResponse(BaseModel):
    id: str
    name: str
    specialization: str
    status: str
    current_job_id: int | None = None
    cpu_load: int
    memory_load: int
    last_seen: datetime

    model_config = ConfigDict(from_attributes=True)

class WebhookPayload(BaseModel):
    event: str
    repo: str
    commit: str
    branch: str
    files_changed: int | None = 1
    language: str | None = "python"


class CIFailedJobSummary(BaseModel):
    """A failed job as shown in lists (no log excerpt, to keep polling cheap)."""

    id: int
    job_id: int
    job_name: str | None = None
    failed_step: str | None = None
    failure_tag: str | None = None
    ai_analysis: dict[str, Any] | None = None
    log_bytes: int | None = None
    html_url: str | None = None
    error_message: str | None = None

    model_config = ConfigDict(from_attributes=True)


class CIFailedJobResponse(CIFailedJobSummary):
    log_excerpt: str | None = None


class CIRunResponse(BaseModel):
    id: int
    repo_full_name: str
    run_id: int
    run_attempt: int
    workflow_name: str | None = None
    head_branch: str | None = None
    head_sha: str | None = None
    html_url: str | None = None
    event: str | None = None
    conclusion: str | None = None
    status: str
    error_message: str | None = None
    received_at: datetime
    analysed_at: datetime | None = None
    failed_jobs: list[CIFailedJobSummary] = []

    model_config = ConfigDict(from_attributes=True)


class CIRunDetail(CIRunResponse):
    failed_jobs: list[CIFailedJobResponse] = []
