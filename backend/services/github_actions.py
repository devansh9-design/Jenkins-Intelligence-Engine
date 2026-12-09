"""Small async client for the GitHub Actions REST API.

Only what Phase 1 needs: list failed runs, list the failed jobs of a run and
download a job's log. Every call has timeouts, retries 5xx/timeouts with
exponential backoff, and backs off on rate limits instead of hammering.

The token is only ever sent to the API host. Job logs are served through a
302 redirect to a short-lived, pre-signed storage URL; that second request is
made without the Authorization header. Nothing here logs the token.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any, Self
from urllib.parse import urlsplit

import httpx

from core.config import settings

logger = logging.getLogger(__name__)

MAX_LOG_BYTES = 10 * 1024 * 1024          # keep at most the last 10 MB of a job log
MAX_DOWNLOAD_BYTES = 200 * 1024 * 1024    # stop reading a runaway log after 200 MB
DEFAULT_TIMEOUT = httpx.Timeout(30.0, connect=10.0)
MAX_RETRIES = 3                           # retries after the first attempt
MAX_RATE_LIMIT_WAIT = 60.0                # longest we are willing to sleep for a rate limit
FAILED_CONCLUSIONS = ("failure", "timed_out")

Sleep = Callable[[float], Awaitable[None]]


class GitHubError(Exception):
    """A GitHub API call failed after retries."""


class LogsUnavailable(GitHubError):
    """The job log is gone (404/410): GitHub keeps logs for a limited time."""


class RateLimited(GitHubError):
    """The rate limit resets later than we are willing to wait."""


@dataclass
class JobLog:
    text: str
    bytes_read: int            # bytes kept in `text`
    truncated: bool            # True if the start of the log was dropped
    total_bytes: int = 0       # bytes downloaded (the whole log unless it hit MAX_DOWNLOAD_BYTES)
    incomplete: bool = False   # True if the download stopped before the end


def _host(url: str) -> str:
    """Host only, so pre-signed query strings never end up in logs."""
    return urlsplit(url).netloc or url


def first_failed_step(job: dict[str, Any]) -> str | None:
    """Name of the first step whose conclusion is failure (or timed_out)."""
    for step in job.get("steps") or []:
        if step.get("conclusion") == "failure":
            return step.get("name")
    for step in job.get("steps") or []:
        if step.get("conclusion") in ("timed_out", "cancelled"):
            return step.get("name")
    return None


class GitHubActionsClient:
    def __init__(
        self,
        token: str | None = None,
        base_url: str | None = None,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
        max_log_bytes: int = MAX_LOG_BYTES,
        max_download_bytes: int = MAX_DOWNLOAD_BYTES,
        max_retries: int = MAX_RETRIES,
        backoff_base: float = 1.0,
        max_rate_limit_wait: float = MAX_RATE_LIMIT_WAIT,
        sleep: Sleep = asyncio.sleep,
        timeout: httpx.Timeout = DEFAULT_TIMEOUT,
    ) -> None:
        token = settings.GITHUB_TOKEN if token is None else token
        self.base_url = (base_url or settings.GITHUB_API_URL).rstrip("/")
        self.max_log_bytes = max_log_bytes
        self.max_download_bytes = max(max_download_bytes, max_log_bytes)
        self.max_retries = max_retries
        self.backoff_base = backoff_base
        self.max_rate_limit_wait = max_rate_limit_wait
        self._sleep = sleep
        api_headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "jenkins-intelligence-engine",
        }
        if token:
            api_headers["Authorization"] = f"Bearer {token}"
        # Two clients: the API one carries the token; the storage one never does.
        self._api = httpx.AsyncClient(
            base_url=self.base_url, headers=api_headers, timeout=timeout,
            transport=transport, follow_redirects=False,
        )
        self._storage = httpx.AsyncClient(
            headers={"User-Agent": "jenkins-intelligence-engine"}, timeout=timeout,
            transport=transport, follow_redirects=True,
        )

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        await self._api.aclose()
        await self._storage.aclose()

    # ── retry / rate-limit plumbing ──────────────────────────────────────────

    def _rate_limit_wait(self, response: httpx.Response) -> float | None:
        """Seconds to wait if this response is a rate-limit rejection, else None."""
        if response.status_code not in (403, 429):
            return None
        retry_after = response.headers.get("Retry-After")
        if retry_after is not None:
            try:
                return max(float(retry_after), 0.0)
            except ValueError:
                return self.backoff_base
        if response.headers.get("X-RateLimit-Remaining") == "0":
            reset = response.headers.get("X-RateLimit-Reset")
            try:
                return max(float(reset) - time.time(), 0.0) + 1.0 if reset else self.backoff_base
            except ValueError:
                return self.backoff_base
        if response.status_code == 429:
            return self.backoff_base
        return None  # a plain 403 (no permission) is not retryable

    async def _send(
        self,
        client: httpx.AsyncClient,
        method: str,
        url: str,
        *,
        params: dict[str, Any] | None = None,
        stream: bool = False,
    ) -> httpx.Response:
        """Send with retries. Returns the final response (stream left open if stream=True)."""
        attempt = 0
        while True:
            try:
                request = client.build_request(method, url, params=params)
                response = await client.send(request, stream=stream)
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                if attempt >= self.max_retries:
                    raise GitHubError(f"{method} {_host(url)} failed after {attempt + 1} attempts: {type(exc).__name__}") from None
                delay = self.backoff_base * (2 ** attempt)
                logger.warning("GitHub request to %s failed (%s); retrying in %.1fs", _host(url), type(exc).__name__, delay)
                attempt += 1
                await self._sleep(delay)
                continue

            wait = self._rate_limit_wait(response)
            retryable_5xx = response.status_code >= 500
            if wait is None and not retryable_5xx:
                return response

            await response.aclose()
            if attempt >= self.max_retries:
                if wait is not None:
                    raise RateLimited(f"GitHub rate limit still exceeded after {attempt + 1} attempts")
                raise GitHubError(f"{method} {_host(url)} returned {response.status_code} after {attempt + 1} attempts")
            if wait is not None:
                if wait > self.max_rate_limit_wait:
                    raise RateLimited(f"GitHub rate limit resets in {wait:.0f}s; not waiting that long")
                delay = wait
                logger.warning("GitHub rate limit hit; backing off %.1fs", delay)
            else:
                delay = self.backoff_base * (2 ** attempt)
                logger.warning("GitHub returned %s from %s; retrying in %.1fs", response.status_code, _host(url), delay)
            attempt += 1
            await self._sleep(delay)

    async def _get_json(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        response = await self._send(self._api, "GET", path, params=params)
        if response.status_code != 200:
            raise GitHubError(f"GET {path} returned {response.status_code}")
        return response.json()

    # ── public API ───────────────────────────────────────────────────────────

    async def list_failed_runs(self, repo: str, limit: int = 20) -> list[dict[str, Any]]:
        """Most recent workflow runs that failed or timed out, newest first.

        GitHub filters runs by one conclusion per request, so this asks for
        each of FAILED_CONCLUSIONS and merges the results by creation time.
        """
        merged: dict[tuple[Any, Any], dict[str, Any]] = {}
        for conclusion in FAILED_CONCLUSIONS:
            for item in await self._list_runs(repo, conclusion, limit):
                merged.setdefault((item.get("id"), item.get("run_attempt")), item)
        runs = sorted(merged.values(), key=lambda r: r.get("created_at") or "", reverse=True)
        return runs[:limit]

    async def _list_runs(self, repo: str, conclusion: str, limit: int) -> list[dict[str, Any]]:
        runs: list[dict[str, Any]] = []
        page = 1
        per_page = max(1, min(limit, 100))
        while len(runs) < limit:
            data = await self._get_json(
                f"/repos/{repo}/actions/runs",
                params={"status": conclusion, "per_page": per_page, "page": page},
            )
            batch = data.get("workflow_runs") or []
            runs.extend(batch)
            if len(batch) < per_page:
                break
            page += 1
        return runs[:limit]

    async def list_failed_jobs(self, repo: str, run_id: int, run_attempt: int | None = None) -> list[dict[str, Any]]:
        """Jobs of one run attempt whose conclusion is failure or timed_out."""
        if run_attempt:
            path = f"/repos/{repo}/actions/runs/{run_id}/attempts/{run_attempt}/jobs"
        else:
            path = f"/repos/{repo}/actions/runs/{run_id}/jobs"
        jobs: list[dict[str, Any]] = []
        page = 1
        while True:
            data = await self._get_json(path, params={"per_page": 100, "page": page})
            batch = data.get("jobs") or []
            jobs.extend(batch)
            if len(batch) < 100:
                break
            page += 1
        return [j for j in jobs if j.get("conclusion") in FAILED_CONCLUSIONS]

    async def download_job_log(self, repo: str, job_id: int) -> JobLog:
        """Download a job's plain-text log, following GitHub's 302 to storage.

        Streams the body and keeps only its last max_log_bytes: the step that
        failed and its error lines are at the end of the log, so that is the part
        to keep. Reading stops at max_download_bytes. 404/410 means the log has
        expired or never existed and raises LogsUnavailable.
        """
        response = await self._send(self._api, "GET", f"/repos/{repo}/actions/jobs/{job_id}/logs")
        if response.status_code in (404, 410):
            raise LogsUnavailable(f"logs for job {job_id} are not available ({response.status_code})")
        if response.status_code in (301, 302, 303, 307, 308):
            location = response.headers.get("Location")
            if not location:
                raise GitHubError(f"log redirect for job {job_id} had no Location header")
            response = await self._send(self._storage, "GET", location, stream=True)
            try:
                if response.status_code in (403, 404, 410):
                    # Pre-signed URL expired or blob gone.
                    raise LogsUnavailable(f"log download for job {job_id} returned {response.status_code}")
                if response.status_code != 200:
                    raise GitHubError(f"log download for job {job_id} returned {response.status_code}")
                return await self._read_capped(response)
            finally:
                await response.aclose()
        if response.status_code == 200:
            text, kept, truncated = self._cap(response.content)
            return JobLog(text, kept, truncated, len(response.content))
        raise GitHubError(f"log request for job {job_id} returned {response.status_code}")

    async def _read_capped(self, response: httpx.Response) -> JobLog:
        """Read the stream, keeping a sliding window of its last max_log_bytes."""
        window = bytearray()
        total = 0
        incomplete = False
        async for chunk in response.aiter_bytes():
            room = self.max_download_bytes - total
            if len(chunk) > room:
                chunk, incomplete = chunk[:room], True
            total += len(chunk)
            window += chunk
            if len(window) > self.max_log_bytes:
                del window[: len(window) - self.max_log_bytes]
            if incomplete:
                break
        return self._tail_log(bytes(window), total, incomplete)

    def _cap(self, data: bytes) -> tuple[str, int, bool]:
        log = self._tail_log(data[-self.max_log_bytes:], len(data), False)
        return log.text, log.bytes_read, log.truncated

    @staticmethod
    def _tail_log(kept: bytes, total: int, incomplete: bool) -> JobLog:
        truncated = total > len(kept)
        if truncated:
            # The window starts mid-line (maybe mid-character): start at the next full line.
            newline = kept.find(b"\n")
            if newline != -1:
                kept = kept[newline + 1:]
        return JobLog(kept.decode("utf-8", errors="replace"), len(kept), truncated, total, incomplete)
