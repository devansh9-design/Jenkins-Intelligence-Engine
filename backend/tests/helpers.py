"""Shared test helpers: a throwaway async DB and a fake GitHub API.

Nothing here touches the network: GitHub is an httpx.MockTransport and the
LLM is a plain function.
"""

import json
import os
from collections.abc import Callable
from typing import Any

import httpx
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import NullPool

import models.domain  # noqa: F401  (registers tables)
from models.database import Base
from services.github_actions import GitHubActionsClient

FIXTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")
REPO = "octo/demo"


def fixture_log(name: str) -> str:
    with open(os.path.join(FIXTURES, name), encoding="utf-8") as fh:
        return fh.read()


async def make_session_factory(path) -> Callable[[], AsyncSession]:
    # NullPool: each connection closes with its session, inside the test's event loop.
    engine = create_async_engine(f"sqlite+aiosqlite:///{path}", poolclass=NullPool)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    return sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)


def workflow_run(run_id: int, *, attempt: int = 1, conclusion: str = "failure", repo: str = REPO) -> dict[str, Any]:
    return {
        "id": run_id,
        "run_attempt": attempt,
        "name": "CI",
        "head_branch": "main",
        "head_sha": "3f2a9c1d0e5b7a8c9d0e1f2a3b4c5d6e7f8a9b0c",
        "html_url": f"https://github.com/{repo}/actions/runs/{run_id}",
        "event": "push",
        "status": "completed",
        "conclusion": conclusion,
        "repository": {"full_name": repo},
    }


def gh_job(job_id: int, name: str, step: str, conclusion: str = "failure") -> dict[str, Any]:
    return {
        "id": job_id,
        "name": name,
        "conclusion": conclusion,
        "html_url": f"https://github.com/{REPO}/actions/runs/1/job/{job_id}",
        "steps": [
            {"name": "Set up job", "conclusion": "success"},
            {"name": "Run actions/checkout@v4", "conclusion": "success"},
            {"name": step, "conclusion": conclusion if conclusion == "failure" else "cancelled"},
            {"name": "Post job cleanup", "conclusion": "success"},
        ],
    }


class FakeGitHub:
    """Routes requests the way api.github.com + its log storage would."""

    STORAGE = "https://results-receiver.actions.githubusercontent.com"

    def __init__(
        self,
        runs: list[dict[str, Any]] | None = None,
        jobs: dict[int, list[dict[str, Any]]] | None = None,
        logs: dict[int, Any] | None = None,
    ) -> None:
        self.runs = runs or []
        self.jobs = jobs or {}
        self.logs = logs or {}     # job_id -> str log, or int status code for the API
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        path = request.url.path
        if request.url.host == "results-receiver.actions.githubusercontent.com":
            job_id = int(path.rsplit("/", 1)[-1])
            return httpx.Response(200, content=self.logs[job_id].encode("utf-8"))
        parts = path.strip("/").split("/")
        if path.endswith("/actions/runs"):
            # Like GitHub, `status` filters by conclusion; runs without one count as failures.
            wanted = request.url.params.get("status")
            runs = [r for r in self.runs if wanted is None or r.get("conclusion", "failure") == wanted]
            return httpx.Response(200, json={"total_count": len(runs), "workflow_runs": runs})
        if parts[-1] == "jobs" and "runs" in parts:
            run_id = int(parts[parts.index("runs") + 1])
            return httpx.Response(200, json={"jobs": self.jobs.get(run_id, [])})
        if parts[-1] == "logs":
            job_id = int(parts[-2])
            log = self.logs.get(job_id)
            if isinstance(log, int):
                return httpx.Response(log, json={"message": "Not Found"})
            return httpx.Response(302, headers={"Location": f"{self.STORAGE}/logs/{job_id}?sig=abc"})
        return httpx.Response(404, json={"message": "Not Found"})

    def client(self, **kwargs: Any) -> GitHubActionsClient:
        async def no_sleep(_: float) -> None:
            return None

        kwargs.setdefault("sleep", no_sleep)
        return GitHubActionsClient(
            token="ghp_testtoken000000000000000000000000",
            base_url="https://api.github.com",
            transport=httpx.MockTransport(self),
            **kwargs,
        )


def stub_analyzer(calls: list[str]) -> Callable[[str, str], dict[str, Any]]:
    def analyse(excerpt: str, tag: str) -> dict[str, Any]:
        calls.append(excerpt)
        return {"root_cause": f"rule says {tag}", "suggested_fix": "fix it", "confidence": "medium", "provider": "stub"}

    return analyse


def read_jsonl(path) -> list[dict[str, Any]]:
    with open(path, encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]
