"""Fetch, parse, classify and analyse one failed GitHub Actions run.

The webhook's Celery task and the backfill CLI both go through
`analyse_ci_run`, so a run analysed either way ends up identical in the DB.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from models.domain import CIFailedJob, CIRun
from services.classifier import classifier
from services.github_actions import (
    GitHubActionsClient,
    GitHubError,
    LogsUnavailable,
    first_failed_step,
)
from services.parser import parse_actions_log
from services.redact import redact

logger = logging.getLogger(__name__)

FAILED_RUN_CONCLUSIONS = ("failure", "timed_out")

Analyzer = Callable[[str, str], dict[str, Any]]


def run_fields(workflow_run: dict[str, Any], repo_full_name: str | None = None) -> dict[str, Any]:
    """CIRun columns from a `workflow_run` object (webhook payload or REST API)."""
    repo = repo_full_name or (workflow_run.get("repository") or {}).get("full_name")
    return {
        "repo_full_name": repo,
        "run_id": int(workflow_run["id"]),
        "run_attempt": int(workflow_run.get("run_attempt") or 1),
        "workflow_name": workflow_run.get("name"),
        "head_branch": workflow_run.get("head_branch"),
        "head_sha": workflow_run.get("head_sha"),
        "html_url": workflow_run.get("html_url"),
        "event": workflow_run.get("event"),
        "conclusion": workflow_run.get("conclusion"),
    }


async def find_run(db: AsyncSession, repo_full_name: str, run_id: int, run_attempt: int) -> CIRun | None:
    result = await db.execute(
        select(CIRun).where(
            CIRun.repo_full_name == repo_full_name,
            CIRun.run_id == run_id,
            CIRun.run_attempt == run_attempt,
        )
    )
    return result.scalars().first()


async def get_or_create_run(
    db: AsyncSession, fields: dict[str, Any], delivery_id: str | None = None
) -> tuple[CIRun, bool]:
    """Insert a CIRun, or return the existing one. Returns (run, created).

    Safe against a concurrent insert of the same run: the unique constraint
    on (repo_full_name, run_id, run_attempt) wins and we re-read the row.
    """
    if delivery_id:
        result = await db.execute(select(CIRun).where(CIRun.delivery_id == delivery_id))
        existing = result.scalars().first()
        if existing:
            return existing, False
    existing = await find_run(db, fields["repo_full_name"], fields["run_id"], fields["run_attempt"])
    if existing:
        return existing, False
    run = CIRun(**fields, status="received", delivery_id=delivery_id)
    db.add(run)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        existing = await find_run(db, fields["repo_full_name"], fields["run_id"], fields["run_attempt"])
        if existing is None:
            raise
        return existing, False
    await db.refresh(run)
    return run, True


async def claim_run(db: AsyncSession, ci_run_id: int, from_statuses: tuple[str, ...] = ("received",)) -> bool:
    """Atomically move a run to `fetching`. Only one caller can win.

    This is what stops a redelivered webhook, or a task retried by Celery,
    from fetching logs and calling the LLM a second time.
    """
    result = await db.execute(
        update(CIRun)
        .where(CIRun.id == ci_run_id, CIRun.status.in_(from_statuses))
        .values(status="fetching", error_message=None)
    )
    await db.commit()
    return result.rowcount == 1


def _default_analyzer(excerpt: str, tag: str) -> dict[str, Any]:
    from services.llm import analyze_error  # imported lazily: builds API clients on import
    return analyze_error(excerpt, tag)


async def analyse_ci_run(
    db: AsyncSession,
    ci_run_id: int,
    gh: GitHubActionsClient,
    *,
    use_llm: bool = True,
    analyzer: Analyzer | None = None,
    claim_from: tuple[str, ...] = ("received",),
) -> CIRun | None:
    """Fetch logs for every failed job of the run and store the analysis.

    Returns the updated run, or None if another worker already claimed it.
    Expired logs (404/410) are recorded on the job and the run, not raised.
    """
    if not await claim_run(db, ci_run_id, claim_from):
        logger.info("CI run %s already claimed; skipping", ci_run_id)
        return None

    # A re-analysis (e.g. the CLI retrying an "error" run) starts from scratch.
    await db.execute(delete(CIFailedJob).where(CIFailedJob.ci_run_id == ci_run_id))
    await db.commit()
    run = await db.get(CIRun, ci_run_id)
    try:
        return await _analyse_claimed(db, run, gh, use_llm, analyzer or _default_analyzer)
    except Exception as exc:  # never leave a run stuck in "fetching"
        logger.exception("Analysis of CI run %s crashed", ci_run_id)
        await db.rollback()
        run = await db.get(CIRun, ci_run_id)
        run.status = "error"
        run.error_message = f"Analysis crashed: {type(exc).__name__}: {exc}"
        run.analysed_at = datetime.now(UTC)
        await db.commit()
        return run


async def _analyse_claimed(
    db: AsyncSession, run: CIRun, gh: GitHubActionsClient, use_llm: bool, analyzer: Analyzer
) -> CIRun:
    errors: list[str] = []
    analysed = 0

    try:
        jobs = await gh.list_failed_jobs(run.repo_full_name, run.run_id, run.run_attempt)
    except GitHubError as exc:
        run.status = "error"
        run.error_message = f"Could not list jobs: {exc}"
        run.analysed_at = datetime.now(UTC)
        await db.commit()
        return run

    for job in jobs:
        failed = CIFailedJob(
            ci_run_id=run.id,
            job_id=int(job["id"]),
            job_name=job.get("name"),
            failed_step=first_failed_step(job),
            html_url=job.get("html_url"),
        )
        try:
            log = await gh.download_job_log(run.repo_full_name, failed.job_id)
        except LogsUnavailable as exc:
            failed.error_message = str(exc)
            errors.append(f"{failed.job_name}: {exc}")
            db.add(failed)
            continue
        except GitHubError as exc:
            failed.error_message = str(exc)
            errors.append(f"{failed.job_name}: {exc}")
            db.add(failed)
            continue

        parsed = parse_actions_log(log.text)
        failed.failed_step = failed.failed_step or parsed.failed_step
        failed.log_excerpt = redact(parsed.excerpt)
        failed.log_bytes = log.bytes_read
        failed.failure_tag = classifier.classify(failed.log_excerpt)
        if log.incomplete:
            failed.error_message = (
                f"log download stopped at {log.total_bytes} bytes; analysed the last {log.bytes_read} bytes read"
            )
        elif log.truncated:
            failed.error_message = f"log was {log.total_bytes} bytes; analysed the last {log.bytes_read}"
        if use_llm:
            failed.ai_analysis = analyzer(failed.log_excerpt, failed.failure_tag)
        db.add(failed)
        analysed += 1

    if not jobs:
        errors.append("GitHub reported no failed jobs for this run attempt")
    run.status = "analysed" if analysed else "error"
    run.error_message = "; ".join(errors) or None
    run.analysed_at = datetime.now(UTC)
    await db.commit()
    return run


async def load_run(db: AsyncSession, ci_run_id: int) -> CIRun | None:
    result = await db.execute(
        select(CIRun).options(selectinload(CIRun.failed_jobs)).where(CIRun.id == ci_run_id)
    )
    return result.scalars().first()
