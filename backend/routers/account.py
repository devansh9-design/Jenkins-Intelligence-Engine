"""GitHub App user authorization and per-account repository selection."""

import base64
import hashlib
import json
import secrets
import time
from urllib.parse import urlencode, urlsplit

import httpx
from cryptography.fernet import Fernet, InvalidToken
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from core.config import settings
from models.database import get_db
from models.domain import DashboardSession, RepositoryChoice

router = APIRouter()
PREFIX = "/api/v1/account"
COOKIE = "ci_session"
FLOW = "ci_login"
MAX_AGE = 8 * 3600


def validate_config():
    if settings.DASHBOARD_MODE not in {"local", "github"}:
        raise ValueError("Use DASHBOARD_MODE=local or github")
    if settings.DASHBOARD_MODE == "local":
        return
    origin = urlsplit(settings.DASHBOARD_ORIGIN)
    if not origin.hostname or origin.username or origin.password or origin.path or origin.query or origin.fragment:
        raise ValueError("DASHBOARD_ORIGIN must be a bare origin without a trailing slash")
    if origin.scheme != "https" and not (origin.scheme == "http" and origin.hostname in {"localhost", "127.0.0.1"}):
        raise ValueError("DASHBOARD_ORIGIN requires HTTPS outside localhost")
    if not all((settings.GITHUB_CLIENT_ID, settings.GITHUB_CLIENT_SECRET, settings.GITHUB_APP_SLUG)):
        raise ValueError("GitHub App configuration is incomplete")
    Fernet(settings.DASHBOARD_KEY)


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def set_cookie(response, name, value, age):
    response.set_cookie(
        name,
        value,
        max_age=age,
        httponly=True,
        samesite="lax",
        secure=settings.DASHBOARD_ORIGIN.startswith("https://"),
        path=PREFIX,
    )


def callback_url():
    return settings.DASHBOARD_ORIGIN + PREFIX + "/callback"


async def github(path, token):
    try:
        async with httpx.AsyncClient(timeout=12) as client:
            response = await client.get(
                "https://api.github.com" + path,
                headers={
                    "Authorization": f"Bearer {token}",
                    "Accept": "application/vnd.github+json",
                },
            )
            response.raise_for_status()
            return response.json()
    except httpx.HTTPStatusError as exc:
        code = exc.response.status_code
        raise HTTPException(code if code in {401, 403, 404, 429} else 502, "GitHub request unavailable") from exc
    except (httpx.HTTPError, ValueError) as exc:
        raise HTTPException(502, "Could not reach GitHub") from exc


@router.get("/login")
async def login():
    verifier = secrets.token_urlsafe(48)
    state = secrets.token_urlsafe(32)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    query = urlencode(
        dict(
            client_id=settings.GITHUB_CLIENT_ID,
            redirect_uri=callback_url(),
            state=state,
            code_challenge=challenge,
            code_challenge_method="S256",
        )
    )
    response = RedirectResponse("https://github.com/login/oauth/authorize?" + query, 303)
    flow = Fernet(settings.DASHBOARD_KEY).encrypt(json.dumps([state, verifier]).encode())
    set_cookie(response, FLOW, flow.decode(), 600)
    return response


@router.get("/callback")
async def callback(request: Request, code: str = "", state: str = "", db: AsyncSession = Depends(get_db)):
    response = RedirectResponse(settings.DASHBOARD_ORIGIN + "/?signin=failed#repositories", 303)
    response.delete_cookie(FLOW, path=PREFIX)
    cipher = Fernet(settings.DASHBOARD_KEY)
    try:
        expected, verifier = json.loads(cipher.decrypt(request.cookies.get(FLOW, "").encode(), ttl=600))
        if not code or not secrets.compare_digest(expected.encode(), state.encode()):
            return response
        async with httpx.AsyncClient(timeout=12) as client:
            result = await client.post(
                "https://github.com/login/oauth/access_token",
                headers={"Accept": "application/json"},
                data=dict(
                    client_id=settings.GITHUB_CLIENT_ID,
                    client_secret=settings.GITHUB_CLIENT_SECRET,
                    code=code,
                    code_verifier=verifier,
                    redirect_uri=callback_url(),
                ),
            )
            result.raise_for_status()
            grant = result.json()
        token = grant["access_token"]
        profile = await github("/user", token)
        age = min(MAX_AGE, int(grant.get("expires_in", MAX_AGE)))
        if age <= 0:
            return response
    except (InvalidToken, ValueError, KeyError, TypeError, httpx.HTTPError, HTTPException):
        return response
    now = int(time.time())
    previous = digest(request.cookies.get(COOKIE, ""))
    await db.execute(
        delete(DashboardSession).where((DashboardSession.expires <= now) | (DashboardSession.digest == previous))
    )
    sid = secrets.token_urlsafe(32)
    db.add(
        DashboardSession(
            digest=digest(sid),
            github_id=profile["id"],
            login=profile["login"],
            encrypted_token=cipher.encrypt(token.encode()).decode(),
            expires=now + age,
        )
    )
    await db.commit()
    set_cookie(response, COOKIE, sid, age)
    response.headers["location"] = settings.DASHBOARD_ORIGIN + "/#repositories"
    return response


async def session(request: Request, db: AsyncSession = Depends(get_db)):
    row = await db.get(DashboardSession, digest(request.cookies.get(COOKIE, "")))
    if not row or row.expires <= time.time():
        raise HTTPException(401, "Sign in with GitHub")
    return row


def token_for(user):
    try:
        return Fernet(settings.DASHBOARD_KEY).decrypt(user.encrypted_token.encode()).decode()
    except InvalidToken as exc:
        raise HTTPException(401, "Please sign in again") from exc


def require_origin(request: Request):
    if request.headers.get("origin") != settings.DASHBOARD_ORIGIN:
        raise HTTPException(403, "Invalid dashboard origin")


@router.post("/logout", dependencies=[Depends(require_origin)])
async def logout(request: Request, db: AsyncSession = Depends(get_db)):
    await db.execute(delete(DashboardSession).where(DashboardSession.digest == digest(request.cookies.get(COOKIE, ""))))
    await db.commit()
    response = Response(status_code=204)
    response.delete_cookie(COOKIE, path=PREFIX)
    return response


@router.get("/me")
async def me(user=Depends(session), db: AsyncSession = Depends(get_db)):
    choice = await db.get(RepositoryChoice, user.github_id)
    return {
        "login": user.login,
        "account_id": user.github_id,
        "selected": choice.repository_id if choice else None,
        "install_url": f"https://github.com/apps/{settings.GITHUB_APP_SLUG}/installations/new",
    }


async def pages(path, key, token):
    for page in range(1, 101):
        batch = (await github(f"{path}?per_page=100&page={page}", token))[key]
        for item in batch:
            yield item
        if len(batch) < 100:
            return
    raise HTTPException(422, "Too many entries to list")


@router.get("/repositories")
async def repositories(user=Depends(session)):
    token = token_for(user)
    result = []
    async for installation in pages("/user/installations", "installations", token):
        if installation.get("suspended_at"):
            continue
        path = f"/user/installations/{installation['id']}/repositories"
        async for repo in pages(path, "repositories", token):
            result.append({k: repo[k] for k in ("id", "full_name", "private")})
    return sorted(result, key=lambda r: r["full_name"].lower())


async def authorize(repo_id, user):
    # GitHub checks the intersection of installation and user permissions.
    repo = await github(f"/repositories/{repo_id}", token_for(user))
    if repo["id"] != repo_id:
        raise HTTPException(403, "Repository not available")
    return repo["full_name"]


@router.put("/selection/{repo_id}", dependencies=[Depends(require_origin)])
async def select_repo(repo_id: int, user=Depends(session), db: AsyncSession = Depends(get_db)):
    if not any(r["id"] == repo_id for r in await repositories(user)):
        raise HTTPException(403, "Select a repository from this installation")
    await db.merge(RepositoryChoice(github_id=user.github_id, repository_id=repo_id))
    await db.commit()
    return {"selected": repo_id}


@router.delete("/selection", dependencies=[Depends(require_origin)])
async def forget_repo(user=Depends(session), db: AsyncSession = Depends(get_db)):
    await db.execute(delete(RepositoryChoice).where(RepositoryChoice.github_id == user.github_id))
    await db.commit()
    return Response(status_code=204)


async def selected_repo(repo_id: int, user=Depends(session), db: AsyncSession = Depends(get_db)):
    choice = await db.get(RepositoryChoice, user.github_id)
    if not choice or choice.repository_id != repo_id:
        raise HTTPException(403, "Choose this repository first")
    return await authorize(repo_id, user)


@router.get("/repositories/{repo_id}/runs")
async def runs(name=Depends(selected_repo), user=Depends(session)):
    return await github(f"/repos/{name}/actions/runs?per_page=20", token_for(user))


@router.get("/repositories/{repo_id}/runs/{run_id}/attempts/{attempt}/jobs")
async def jobs(run_id: int, attempt: int, name=Depends(selected_repo), user=Depends(session)):
    return await github(f"/repos/{name}/actions/runs/{run_id}/attempts/{attempt}/jobs?per_page=100", token_for(user))


@router.post("/repositories/{repo_id}/jobs/{job_id}/diagnosis", dependencies=[Depends(require_origin)])
async def diagnosis(job_id: int, ai: bool = False, name=Depends(selected_repo), user=Depends(session)):
    from asyncio import to_thread

    from services.diagnosis import diagnose
    from services.github_actions import GitHubActionsClient, GitHubError

    token = token_for(user)
    repo = await github(f"/repos/{name}", token)
    if repo.get("private", True):
        raise HTTPException(403, "Diagnosis supports public repositories only")
    job = await github(f"/repos/{name}/actions/jobs/{job_id}", token)
    if job.get("conclusion") not in {"failure", "timed_out"}:
        raise HTTPException(409, "Choose a failed or timed-out job")
    try:
        async with GitHubActionsClient(token=token, max_log_bytes=256_000, max_download_bytes=5_000_000,
                                       max_retries=1, max_rate_limit_wait=2) as client:
            log = await client.download_job_log(name, job_id)
    except (GitHubError, httpx.HTTPError) as exc:
        raise HTTPException(502, "Job log unavailable or expired") from exc
    if log.incomplete:
        raise HTTPException(422, "Log exceeds the analysis limit")
    result = await to_thread(diagnose, log.text, job["conclusion"])
    result["ai_available"] = bool(settings.GROQ_API_KEY and result["evidence"])
    if ai and result["ai_available"]:
        from services.llm import analyze_error

        analysis = await to_thread(analyze_error, "\n".join(result["evidence"]), result["category"])
        if analysis["provider"] == "groq":
            result["ai"] = analysis
    return result
