from datetime import UTC, datetime

from sqlalchemy import JSON, BigInteger, Column, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import relationship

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
    created_at = Column(DateTime, default=lambda: datetime.now(UTC))
    updated_at = Column(DateTime, default=lambda: datetime.now(UTC), onupdate=lambda: datetime.now(UTC))
    worker_id = Column(String, nullable=True)

    # Priority scheduling fields
    priority = Column(Integer, default=0, index=True)        # 0-100 score, higher = more urgent
    repo_name = Column(String, nullable=True, index=True)    # e.g. "payments-service"
    branch = Column(String, nullable=True)                   # e.g. "main", "feature/dark-mode"
    commit_hash = Column(String, nullable=True)              # e.g. "a3f8b2c"
    files_changed = Column(Integer, default=0)               # number of files modified in push

class WorkerNode(Base):
    __tablename__ = "workers"

    id = Column(String, primary_key=True, index=True)
    name = Column(String)
    specialization = Column(String)
    status = Column(String, default="idle") # idle, busy, offline
    current_job_id = Column(Integer, nullable=True)
    cpu_load = Column(Integer, default=0)
    memory_load = Column(Integer, default=0)
    last_seen = Column(DateTime, default=lambda: datetime.now(UTC))


class CIRun(Base):
    """A failed GitHub Actions workflow run (one row per run attempt)."""

    __tablename__ = "ci_runs"
    __table_args__ = (
        UniqueConstraint("repo_full_name", "run_id", "run_attempt", name="uq_ci_run_attempt"),
    )

    id = Column(Integer, primary_key=True, index=True)
    repo_full_name = Column(String, nullable=False, index=True)   # e.g. "octo/Truck-Flow"
    run_id = Column(BigInteger, nullable=False)
    run_attempt = Column(Integer, nullable=False, default=1)
    workflow_name = Column(String, nullable=True)
    head_branch = Column(String, nullable=True)
    head_sha = Column(String, nullable=True)
    html_url = Column(String, nullable=True)
    event = Column(String, nullable=True)                          # push, pull_request, ...
    conclusion = Column(String, nullable=True)                     # failure, timed_out
    status = Column(String, nullable=False, default="received")    # received, fetching, analysed, error
    error_message = Column(Text, nullable=True)
    delivery_id = Column(String, nullable=True, unique=True)       # X-GitHub-Delivery of the first delivery
    received_at = Column(DateTime, default=lambda: datetime.now(UTC))
    analysed_at = Column(DateTime, nullable=True)

    failed_jobs = relationship(
        "CIFailedJob",
        back_populates="run",
        cascade="all, delete-orphan",
        order_by="CIFailedJob.id",
    )


class CIFailedJob(Base):
    """One failed job inside a CIRun, with its parsed log excerpt and analysis."""

    __tablename__ = "ci_failed_jobs"

    id = Column(Integer, primary_key=True, index=True)
    ci_run_id = Column(Integer, ForeignKey("ci_runs.id", ondelete="CASCADE"), nullable=False, index=True)
    job_id = Column(BigInteger, nullable=False)
    job_name = Column(String, nullable=True)
    failed_step = Column(String, nullable=True)
    log_excerpt = Column(Text, nullable=True)        # redacted, at most 8 KB
    failure_tag = Column(String, nullable=True, index=True)
    ai_analysis = Column(JSON, nullable=True)        # root_cause, suggested_fix, confidence, provider
    log_bytes = Column(Integer, nullable=True)       # bytes downloaded (capped at 10 MB)
    html_url = Column(String, nullable=True)
    error_message = Column(Text, nullable=True)      # e.g. logs expired (404/410)

    run = relationship("CIRun", back_populates="failed_jobs")


class DashboardSession(Base):
    __tablename__ = "dashboard_sessions"

    digest = Column(String(64), primary_key=True)
    github_id = Column(BigInteger, nullable=False)
    login = Column(String, nullable=False)
    encrypted_token = Column(Text, nullable=False)
    expires = Column(BigInteger, nullable=False, index=True)


class RepositoryChoice(Base):
    __tablename__ = "repository_choices"

    github_id = Column(BigInteger, primary_key=True)
    repository_id = Column(BigInteger, nullable=False)
