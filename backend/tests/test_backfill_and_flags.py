"""Backfill CLI end to end (mocked GitHub + stub LLM), SIMULATION_MODE, ci-runs API."""

import asyncio
import io

import pytest
from fastapi.testclient import TestClient

import scripts.backfill_failed_runs as cli
from core.celery_app import build_beat_schedule, celery_app
from core.config import settings
from main import app
from tests.helpers import (
    REPO,
    FakeGitHub,
    fixture_log,
    gh_job,
    make_session_factory,
    read_jsonl,
    stub_analyzer,
    workflow_run,
)

EXPORT_KEYS = {
    "repo", "run_id", "run_attempt", "workflow", "head_branch", "head_sha", "run_url",
    "job_id", "job", "job_url", "failed_step", "excerpt", "rule_tag", "llm", "error",
}


def fake_repo() -> FakeGitHub:
    return FakeGitHub(
        runs=[workflow_run(201), workflow_run(202), workflow_run(203)],
        jobs={
            201: [gh_job(11, "test", "Run pytest -q")],
            202: [gh_job(12, "web", "Run npm run build"), gh_job(13, "e2e", "Run ./scripts/integration.sh", "timed_out")],
            203: [gh_job(14, "deps", "Run npm install")],
        },
        logs={
            11: fixture_log("pytest_failure.log"),
            12: fixture_log("typescript_error.log"),
            13: fixture_log("job_timeout.log"),
            14: 410,
        },
    )


def run_backfill(tmp_path, fake, factory=None, **kwargs):
    out = io.StringIO()
    calls = []

    async def go():
        nonlocal factory
        factory = factory or await make_session_factory(tmp_path / "bf.db")
        async with fake.client() as gh:
            rows = await cli.backfill(REPO, 20, gh=gh, session_factory=factory,
                                      analyzer=stub_analyzer(calls), out=out, **kwargs)
        return rows, factory

    rows, factory = asyncio.run(go())
    return rows, out.getvalue(), calls, factory


def test_backfill_end_to_end_with_export(tmp_path):
    export = tmp_path / "bench" / "runs.jsonl"
    rows, output, calls, _ = run_backfill(tmp_path, fake_repo(), export_path=str(export))

    lines = read_jsonl(export)
    assert lines == rows and len(lines) == 4
    assert all(set(row) == EXPORT_KEYS for row in lines)
    by_job = {row["job_id"]: row for row in lines}
    assert by_job[11]["rule_tag"] == "test_failure" and by_job[11]["failed_step"] == "Run pytest -q"
    assert by_job[12]["rule_tag"] == "lint_type_error"
    assert by_job[13]["rule_tag"] == "timeout"
    assert by_job[11]["llm"]["provider"] == "stub"
    assert by_job[14]["excerpt"] is None and "410" in by_job[14]["error"]
    assert by_job[11]["repo"] == REPO and by_job[11]["run_id"] == 201
    assert len(calls) == 3
    assert "Found 3 failed run(s)" in output and "Wrote 4 job(s)" in output


def test_backfill_no_llm(tmp_path):
    rows, _, calls, _ = run_backfill(tmp_path, fake_repo(), use_llm=False)
    assert calls == [] and all(r["llm"] is None for r in rows)


def test_backfill_is_idempotent(tmp_path):
    rows1, _, calls1, factory = run_backfill(tmp_path, fake_repo())
    fake = fake_repo()
    rows2, output, calls2, _ = run_backfill(tmp_path, fake, factory=factory)
    assert len(calls1) == 3                 # first run: the three jobs whose logs were available
    # Analysed runs are not fetched or sent to the LLM again; the errored one (203) is retried.
    assert "already analysed" in output
    assert len(calls2) == 0
    assert sorted(r["job_id"] for r in rows2) == sorted(r["job_id"] for r in rows1)
    log_requests = [r for r in fake.requests if r.url.path.endswith("/logs")]
    assert [r.url.path.split("/")[-2] for r in log_requests] == ["14"]


def test_cli_requires_a_token(monkeypatch, capsys):
    monkeypatch.setattr(settings, "GITHUB_TOKEN", "")
    assert cli.main(["--repo", "octo/demo"]) == 2
    assert "GITHUB_TOKEN" in capsys.readouterr().err


def test_cli_rejects_bad_repo():
    with pytest.raises(SystemExit):
        cli.main(["--repo", "nodash"])


# ── SIMULATION_MODE ──────────────────────────────────────────────────────────

def test_beat_schedule_without_simulation():
    schedule = build_beat_schedule(False)
    tasks = {v["task"] for v in schedule.values()}
    assert tasks == {"tasks.scheduler.assign_jobs_to_workers"}


def test_beat_schedule_with_simulation():
    tasks = {v["task"] for v in build_beat_schedule(True).values()}
    assert tasks == {"tasks.scheduler.assign_jobs_to_workers", "tasks.scheduler.simulate_git_pushes"}


def test_simulation_is_off_by_default():
    assert settings.SIMULATION_MODE is False
    assert "simulate-git-pushes" not in celery_app.conf.beat_schedule


def test_ci_task_is_registered_with_celery():
    assert "tasks.ci_runs" in celery_app.conf.include


# ── API ──────────────────────────────────────────────────────────────────────

@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def test_status_reports_simulation_flag(client, monkeypatch):
    assert client.get("/api/v1/status").json() == {"simulation_mode": False}
    monkeypatch.setattr(settings, "SIMULATION_MODE", True)
    assert client.get("/api/v1/status").json() == {"simulation_mode": True}


def test_ci_runs_list_filters_and_detail(client):
    import uuid

    from models.database import SessionLocal, engine
    from models.domain import CIFailedJob
    from services.ci_analysis import get_or_create_run, run_fields

    repo = f"octo/api-{uuid.uuid4().hex[:8]}"

    async def seed():
        async with SessionLocal() as db:
            ids = []
            for i, tag in enumerate(["test_failure", "timeout"]):
                run, _ = await get_or_create_run(db, run_fields(workflow_run(900 + i, repo=repo), repo))
                db.add(CIFailedJob(ci_run_id=run.id, job_id=i, job_name="j", failure_tag=tag,
                                   log_excerpt="excerpt text", failed_step="Run x"))
                ids.append(run.id)
            await db.commit()
        await engine.dispose()   # don't leave a pooled connection bound to this event loop
        return ids

    first_id, second_id = asyncio.run(seed())

    runs = client.get("/api/v1/ci-runs", params={"repo": repo}).json()
    assert [r["id"] for r in runs] == [second_id, first_id]          # newest first
    assert "log_excerpt" not in runs[0]["failed_jobs"][0]           # list stays light

    tagged = client.get("/api/v1/ci-runs", params={"repo": repo, "tag": "timeout"}).json()
    assert [r["id"] for r in tagged] == [second_id]
    assert len(client.get("/api/v1/ci-runs", params={"repo": repo, "limit": 1}).json()) == 1

    detail = client.get(f"/api/v1/ci-runs/{first_id}").json()
    assert detail["failed_jobs"][0]["log_excerpt"] == "excerpt text"
    assert client.get("/api/v1/ci-runs/999999999").status_code == 404
