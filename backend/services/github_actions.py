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
from dataclasses import dataclass
from typing import Any, Awaitable, Callable, Dict, List, Optional
from urllib.parse import urlsplit

import httpx

from core.config import settings

logger = logging.getLogger(__name__)

MAX_LOG_BYTES = 10 * 1024 * 1024          # stop downloading a job log after 10 MB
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
    bytes_read: int
    truncated: bool


def _host(url: str) -> str:
    """Host only, so pre-signed query strings never end up in logs."""
    return urlsplit(url).netloc or url


def first_failed_step(job: Dict[str, Any]) -> Optional[str]:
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
        token: Optional[str] = None,
        base_url: Optional[str] = None,
        *,
        transport: Optional[httpx.AsyncBaseTransport] = None,
        max_log_bytes: int = MAX_LOG_BYTES,
        max_retries: int = MAX_RETRIES,
        backoff_base: float = 1.0,
        max_rate_limit_wait: float = MAX_RATE_LIMIT_WAIT,
        sleep: Sleep = asyncio.sleep,
        timeout: httpx.Timeout = DEFAULT_TIMEOUT,
    ) -> None:
        token = settings.GITHUB_TOKEN if token is None else token
        self.base_url = (base_url or settings.GITHUB_API_URL).rstrip("/")
        self.max_log_bytes = max_log_bytes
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

    async def __aenter__(self) -> "GitHubActionsClient":
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        await self._api.aclose()
        await self._storage.aclose()

    # ── retry / rate-limit plumbing ──────────────────────────────────────────

    def _rate_limit_wait(self, response: httpx.Response) -> Optional[float]:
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
        params: Optional[Dict[str, Any]] = None,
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

    async def _get_json(self, path: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        response = await self._send(self._api, "GET", path, params=params)
        if response.status_code != 200:
            raise GitHubError(f"GET {path} returned {response.status_code}")
        return response.json()

    # ── public API ───────────────────────────────────────────────────────────

    async def list_failed_runs(self, repo: str, limit: int = 20) -> List[Dict[str, Any]]:
        """Most recent workflow runs whose conclusion is failure, newest first."""
        runs: List[Dict[str, Any]] = []
        page = 1
        per_page = max(1, min(limit, 100))
        while len(runs) < limit:
            data = await self._get_json(
                f"/repos/{repo}/actions/runs",
                params={"status": "failure", "per_page": per_page, "page": page},
            )
            batch = data.get("workflow_runs") or []
            runs.extend(batch)
            if len(batch) < per_page:
                break
            page += 1
        return runs[:limit]

    async def list_failed_jobs(self, repo: str, run_id: int, run_attempt: Optional[int] = None) -> List[Dict[str, Any]]:
        """Jobs of one run attempt whose conclusion is failure or timed_out."""
        if run_attempt:
            path = f"/repos/{repo}/actions/runs/{run_id}/attempts/{run_attempt}/jobs"
        else:
            path = f"/repos/{repo}/actions/runs/{run_id}/jobs"
        jobs: List[Dict[str, Any]] = []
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

        Streams the body and stops at max_log_bytes. 404/410 means the log has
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
            return JobLog(*self._cap(response.content))
        raise GitHubError(f"log request for job {job_id} returned {response.status_code}")

    async def _read_capped(self, response: httpx.Response) -> JobLog:
        chunks: List[bytes] = []
        total = 0
        truncated = False
        async for chunk in response.aiter_bytes():
            remaining = self.max_log_bytes - total
            if len(chunk) >= remaining:
                chunks.append(chunk[:remaining])
                total += remaining
                truncated = len(chunk) > remaining
                if truncated:
                    break
                continue
            chunks.append(chunk)
            total += len(chunk)
        data = b"".join(chunks)
        return JobLog(data.decode("utf-8", errors="replace"), total, truncated)

    def _cap(self, data: bytes) -> tuple[str, int, bool]:
        truncated = len(data) > self.max_log_bytes
        data = data[: self.max_log_bytes]
        return data.decode("utf-8", errors="replace"), len(data), truncated
