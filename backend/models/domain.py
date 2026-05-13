from sqlalchemy import Column, Integer, String, Boolean, DateTime, Text, JSON
from datetime import datetime, timezone
from models.database import Base

class JobRecord(Base):
    __tablename__ = "jobs"

    id = Column(Integer, primary_key=True, index=True)
    job_name = Column(String, index=True)
    status = Column(String, default="queued") # queued, in_progress, success, failed
    stage = Column(String, default="pending") # pending, checkout, build, test
    language = Column(String, default="python")
    log_output = Column(Text, nullable=True)
    failure_tag = Column(String, nullable=True)
    ai_analysis = Column(JSON, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))
    worker_id = Column(String, nullable=True)

<<<<<<< HEAD
=======
    # Priority scheduling fields
    priority = Column(Integer, default=0, index=True)        # 0-100 score, higher = more urgent
    repo_name = Column(String, nullable=True, index=True)    # e.g. "payments-service"
    branch = Column(String, nullable=True)                   # e.g. "main", "feature/dark-mode"
    commit_hash = Column(String, nullable=True)              # e.g. "a3f8b2c"
    files_changed = Column(Integer, default=0)               # number of files modified in push

>>>>>>> 9e8906b (Initial commit for Jenkins Intelligence Engine)
class WorkerNode(Base):
    __tablename__ = "workers"

    id = Column(String, primary_key=True, index=True)
    name = Column(String)
    specialization = Column(String)
    status = Column(String, default="idle") # idle, busy, offline
    current_job_id = Column(Integer, nullable=True)
    cpu_load = Column(Integer, default=0)
    memory_load = Column(Integer, default=0)
    last_seen = Column(DateTime, default=lambda: datetime.now(timezone.utc))
