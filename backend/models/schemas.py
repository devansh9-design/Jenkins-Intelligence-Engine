from pydantic import BaseModel
from typing import Optional, Dict, Any, List
from datetime import datetime

class JobBase(BaseModel):
    job_name: str
    language: str

class JobCreate(JobBase):
<<<<<<< HEAD
    pass
=======
    repo_name: Optional[str] = None
    branch: Optional[str] = None
    commit_hash: Optional[str] = None
    files_changed: Optional[int] = 0
>>>>>>> 9e8906b (Initial commit for Jenkins Intelligence Engine)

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
<<<<<<< HEAD
=======
    priority: int = 0
    repo_name: Optional[str] = None
    branch: Optional[str] = None
    commit_hash: Optional[str] = None
    files_changed: int = 0
>>>>>>> 9e8906b (Initial commit for Jenkins Intelligence Engine)

    class Config:
        from_attributes = True

class WorkerResponse(BaseModel):
    id: str
    name: str
    specialization: str
    status: str
    current_job_id: Optional[int] = None
    cpu_load: int
    memory_load: int
    last_seen: datetime

    class Config:
        from_attributes = True

class WebhookPayload(BaseModel):
    event: str
    repo: str
    commit: str
    branch: str
<<<<<<< HEAD
=======
    files_changed: Optional[int] = 1
    language: Optional[str] = "python"
>>>>>>> 9e8906b (Initial commit for Jenkins Intelligence Engine)
