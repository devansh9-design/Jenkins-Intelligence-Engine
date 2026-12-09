"""Analyse recent failed GitHub Actions runs of a repo, without webhooks.

    python -m scripts.backfill_failed_runs --repo owner/name --limit 20 \
        [--no-llm] [--export data/benchmark/runs.jsonl]

Each run goes through services.ci_analysis.analyse_ci_run, the same code the
webhook's Celery task uses, and is stored in DATABASE_URL so it shows up on
the dashboard. --export writes one JSON line per failed job.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from collections.abc import Callable
from typing import Any, TextIO

from sqlalchemy.ext.asyncio import AsyncSession

from core.config import settings
from models.database import Base, SessionLocal, engine
from models.domain import CIRun
from services.ci_analysis import Analyzer, analyse_ci_run, get_or_create_run, load_run, run_fields
from services.github_actions import GitHubActionsClient, GitHubError

SessionFactory = Callable[[], AsyncSession]


def export_rows(run: CIRun) -> list[dict[str, Any]]:
    """One JSON-serialisable row per failed job, for Phase 3 labelling."""
    return [
        {
            "repo": run.repo_full_name,
            "run_id": run.run_id,
            "run_attempt": run.run_attempt,
            "workflow": run.workflow_name,
            "head_branch": run.head_branch,
            "head_sha": run.head_sha,
            "run_url": run.html_url,
            "job_id": job.job_id,
            "job": job.job_name,
            "job_url": job.html_url,
            "failed_step": job.failed_step,
            "excerpt": job.log_excerpt,
            "rule_tag": job.failure_tag,
            "llm": job.ai_analysis,
            "error": job.error_message,
        }
        for job in run.failed_jobs
    ]


def _write_export(path: str, rows: list[dict[str, Any]]) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.writelines(json.dumps(row, ensure_ascii=False) + "\n" for row in rows)


def _short(text: str | None, n: int) -> str:
    text = (text or "-").replace("\n", " ")
    return text if len(text) <= n else text[: n - 3] + "..."


async def backfill(
    repo: str,
    limit: int,
    *,
    use_llm: bool = True,
    export_path: str | None = None,
    gh: GitHubActionsClient | None = None,
    session_factory: SessionFactory = SessionLocal,
    analyzer: Analyzer | None = None,
    out: TextIO = sys.stdout,
) -> list[dict[str, Any]]:
    own_client = gh is None
    gh = gh or GitHubActionsClient()
    rows: list[dict[str, Any]] = []
    try:
        runs = await gh.list_failed_runs(repo, limit)
        print(f"Found {len(runs)} failed run(s) in {repo}", file=out)
        for wr in runs:
            async with session_factory() as db:
                run, _ = await get_or_create_run(db, run_fields(wr, repo))
                ci_run_id = run.id
                if run.status in ("received", "error"):
                    await analyse_ci_run(
                        db, ci_run_id, gh, use_llm=use_llm, analyzer=analyzer,
                        claim_from=("received", "error"),
                    )
                    note = ""
                else:
                    note = f" (already {run.status}, not re-analysed)"
                db.expire_all()
                run = await load_run(db, ci_run_id)

            print(
                f"\nrun {run.run_id} #{run.run_attempt}  {run.workflow_name}  "
                f"{run.head_branch}@{(run.head_sha or '')[:7]}  [{run.status}]{note}",
                file=out,
            )
            if run.error_message:
                print(f"  ! {_short(run.error_message, 160)}", file=out)
            for job in run.failed_jobs:
                print(
                    f"  - {_short(job.job_name, 40)} | step: {_short(job.failed_step, 40)} | "
                    f"tag: {job.failure_tag or '-'} | {job.log_bytes or 0} bytes",
                    file=out,
                )
                if job.ai_analysis:
                    print(f"    root cause ({job.ai_analysis.get('provider')}): "
                          f"{_short(job.ai_analysis.get('root_cause'), 140)}", file=out)
            rows.extend(export_rows(run))
    finally:
        if own_client:
            await gh.aclose()

    if export_path:
        await asyncio.to_thread(_write_export, export_path, rows)
        print(f"\nWrote {len(rows)} job(s) to {export_path}", file=out)
    return rows


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Analyse recent failed GitHub Actions runs.")
    parser.add_argument("--repo", required=True, help="owner/name")
    parser.add_argument("--limit", type=int, default=20, help="how many recent failed or timed-out runs (default 20)")
    parser.add_argument("--no-llm", action="store_true", help="skip LLM analysis (rules only)")
    parser.add_argument("--export", metavar="PATH", help="write one JSON line per failed job")
    args = parser.parse_args(argv)

    if "/" not in args.repo:
        parser.error("--repo must look like owner/name")
    if not settings.GITHUB_TOKEN:
        # Job logs need an authenticated request, even for public repos.
        print("GITHUB_TOKEN is not set (fine-grained PAT with Actions: read).", file=sys.stderr)
        return 2

    async def _run() -> None:
        engine.echo = False  # keep CLI output readable
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        await backfill(args.repo, args.limit, use_llm=not args.no_llm, export_path=args.export)
        await engine.dispose()

    try:
        asyncio.run(_run())
    except GitHubError as exc:
        print(f"GitHub error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
