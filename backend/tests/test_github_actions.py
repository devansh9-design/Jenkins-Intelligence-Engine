"""GitHubActionsClient against a mocked GitHub (httpx.MockTransport)."""

import asyncio
import time
from typing import List

import httpx
import pytest

from services.github_actions import (
    GitHubActionsClient,
    GitHubError,
    LogsUnavailable,
    RateLimited,
    first_failed_step,
)
from tests.helpers import REPO, FakeGitHub, gh_job

API = "https://api.github.com"
STORAGE = "https://results-receiver.actions.githubusercontent.com/logs/7?sig=abc"
TOKEN = "ghp_testtoken000000000000000000000000"


def make_client(handler, sleeps: List[float] = None, **kwargs) -> GitHubActionsClient:
    sleeps = sleeps if sleeps is not None else []

    async def fake_sleep(seconds: float) -> None:
        sleeps.append(seconds)

    return GitHubActionsClient(
        token=TOKEN, base_url=API, transport=httpx.MockTransport(handler), sleep=fake_sleep, **kwargs
    )


def run(coro):
    return asyncio.run(coro)


def redirect_then(body_handler):
    """API answers 302 to storage; storage is served by body_handler."""
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "api.github.com":
            return httpx.Response(302, headers={"Location": STORAGE})
        return body_handler(request)
    return handler


def test_follows_302_without_leaking_the_token():
    seen = []

    def storage(request):
        seen.append(request)
        return httpx.Response(200, content=b"\xef\xbb\xbfhello log")

    async def go():
        async with make_client(redirect_then(storage)) as gh:
            return await gh.download_job_log(REPO, 7)

    log = run(go())
    assert log.text == "﻿hello log"
    assert log.bytes_read == len(b"\xef\xbb\xbfhello log") and not log.truncated
    assert "authorization" not in {k.lower() for k in seen[0].headers}


def test_api_requests_carry_the_token():
    fake = FakeGitHub(jobs={1: [gh_job(5, "build", "Run pytest")]})

    async def go():
        async with fake.client() as gh:
            await gh.list_failed_jobs(REPO, 1, 1)

    run(go())
    assert fake.requests[0].headers["authorization"] == f"Bearer {TOKEN}"
    assert fake.requests[0].url.path == f"/repos/{REPO}/actions/runs/1/attempts/1/jobs"


def test_download_is_capped_while_streaming():
    chunk = b"x" * 1024
    served = []

    class Endless(httpx.AsyncByteStream):
        async def __aiter__(self):
            for _ in range(10_000):        # would be 10 MB if read to the end
                served.append(1)
                yield chunk

    def storage(request):
        return httpx.Response(200, stream=Endless())

    async def go():
        async with make_client(redirect_then(storage), max_log_bytes=5000) as gh:
            return await gh.download_job_log(REPO, 7)

    log = run(go())
    assert log.bytes_read == 5000 and len(log.text) == 5000 and log.truncated
    assert len(served) < 10                 # stopped early, did not drain the stream


def test_default_cap_is_10_mb():
    assert make_client(lambda r: httpx.Response(200)).max_log_bytes == 10 * 1024 * 1024


def test_retries_502_with_backoff():
    calls = []

    def handler(request):
        calls.append(request)
        if len(calls) < 3:
            return httpx.Response(502)
        return httpx.Response(200, json={"workflow_runs": [{"id": 1}]})

    sleeps: List[float] = []

    async def go():
        async with make_client(handler, sleeps) as gh:
            return await gh.list_failed_runs(REPO, 5)

    assert run(go()) == [{"id": 1}]
    assert len(calls) == 3
    assert sleeps == [1.0, 2.0]


def test_gives_up_after_three_retries():
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(503)

    async def go():
        async with make_client(handler) as gh:
            await gh.list_failed_runs(REPO, 5)

    with pytest.raises(GitHubError):
        run(go())
    assert len(calls) == 4                  # first try + 3 retries


def test_retries_timeouts():
    calls = []

    def handler(request):
        calls.append(request)
        if len(calls) == 1:
            raise httpx.ReadTimeout("slow", request=request)
        return httpx.Response(200, json={"jobs": []})

    async def go():
        async with make_client(handler) as gh:
            return await gh.list_failed_jobs(REPO, 1)

    assert run(go()) == []
    assert len(calls) == 2


@pytest.mark.parametrize("status", [404, 410])
def test_expired_logs_raise_logs_unavailable(status):
    async def go():
        async with make_client(lambda r: httpx.Response(status)) as gh:
            await gh.download_job_log(REPO, 7)

    with pytest.raises(LogsUnavailable):
        run(go())


def test_expired_storage_url_is_logs_unavailable():
    async def go():
        async with make_client(redirect_then(lambda r: httpx.Response(410))) as gh:
            await gh.download_job_log(REPO, 7)

    with pytest.raises(LogsUnavailable):
        run(go())


def test_rate_limit_waits_for_retry_after():
    calls = []

    def handler(request):
        calls.append(request)
        if len(calls) == 1:
            return httpx.Response(429, headers={"Retry-After": "7"})
        return httpx.Response(200, json={"jobs": []})

    sleeps: List[float] = []

    async def go():
        async with make_client(handler, sleeps) as gh:
            await gh.list_failed_jobs(REPO, 1)

    run(go())
    assert sleeps == [7.0]


def test_rate_limit_waits_until_reset():
    reset = int(time.time()) + 20
    calls = []

    def handler(request):
        calls.append(request)
        if len(calls) == 1:
            return httpx.Response(403, headers={"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": str(reset)})
        return httpx.Response(200, json={"jobs": []})

    sleeps: List[float] = []

    async def go():
        async with make_client(handler, sleeps) as gh:
            await gh.list_failed_jobs(REPO, 1)

    run(go())
    assert len(sleeps) == 1 and 15 <= sleeps[0] <= 22


def test_rate_limit_too_far_away_raises_instead_of_hanging():
    reset = int(time.time()) + 3600
    headers = {"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": str(reset)}

    async def go():
        async with make_client(lambda r: httpx.Response(403, headers=headers)) as gh:
            await gh.list_failed_jobs(REPO, 1)

    with pytest.raises(RateLimited):
        run(go())


def test_plain_403_is_not_retried():
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(403, json={"message": "Resource not accessible by personal access token"})

    async def go():
        async with make_client(handler) as gh:
            await gh.list_failed_jobs(REPO, 1)

    with pytest.raises(GitHubError):
        run(go())
    assert len(calls) == 1


def test_only_failed_and_timed_out_jobs_are_kept():
    jobs = [gh_job(1, "lint", "Run ruff"), gh_job(2, "e2e", "Run e2e", "timed_out"),
            {"id": 3, "name": "ok", "conclusion": "success", "steps": []}]
    fake = FakeGitHub(jobs={9: jobs})

    async def go():
        async with fake.client() as gh:
            return await gh.list_failed_jobs(REPO, 9, 1)

    assert [j["id"] for j in run(go())] == [1, 2]


def test_first_failed_step():
    assert first_failed_step(gh_job(1, "build", "Run pytest -q")) == "Run pytest -q"
    assert first_failed_step(gh_job(1, "build", "Run e2e", "timed_out")) == "Run e2e"
    assert first_failed_step({"steps": []}) is None


def test_list_failed_runs_asks_for_failures_and_respects_limit():
    fake = FakeGitHub(runs=[{"id": i} for i in range(10)])

    async def go():
        async with fake.client() as gh:
            return await gh.list_failed_runs(REPO, 3)

    assert [r["id"] for r in run(go())] == [0, 1, 2]
    assert fake.requests[0].url.params["status"] == "failure"
