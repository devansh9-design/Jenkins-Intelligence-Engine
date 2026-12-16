import asyncio
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from core.config import settings
from main import create_app
from models.database import get_db
from routers.account import PREFIX
from tests.helpers import make_session_factory

ORIGIN = "https://dashboard.example"
HEADERS = {"origin": ORIGIN}


@pytest.fixture
def browser(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DASHBOARD_MODE", "github")
    monkeypatch.setattr(settings, "DASHBOARD_ORIGIN", ORIGIN)
    monkeypatch.setattr(settings, "GITHUB_CLIENT_ID", "sample")
    monkeypatch.setattr(settings, "GITHUB_CLIENT_SECRET", "placeholder")
    monkeypatch.setattr(settings, "GITHUB_APP_SLUG", "ci-monitor")
    monkeypatch.setattr(settings, "DASHBOARD_KEY", Fernet.generate_key().decode())
    factory = asyncio.run(make_session_factory(tmp_path / "accounts.db"))

    async def sessions():
        async with factory() as db:
            yield db

    def handler(req):
        path = req.url.path
        if path == "/login/oauth/access_token":
            data = parse_qs(req.content.decode())
            assert data["code_verifier"]
            return httpx.Response(200, json={"access_token": data["code"][0]})
        name = req.headers["authorization"].split()[-1]
        uid = 1 if name == "alice" else 2
        repo = {"id": uid, "full_name": name + "/project", "private": True}
        routes = {
            f"/repos/{name}/project": {**repo, "private": name == "bob"},
            f"/repos/{name}/project/actions/jobs/9": {"conclusion": "failure"},
            f"/repos/{name}/project/actions/jobs/10": {"conclusion": "success"},
            "/user": {"login": name, "id": uid},
            "/user/installations": {"installations": [{"id": 5}]},
            "/user/installations/5/repositories": {"repositories": [repo]},
            f"/repositories/{uid}": repo,
            f"/repos/{name}/project/actions/runs": {"workflow_runs": [{"id": 42}]},
            f"/repos/{name}/project/actions/runs/42/attempts/1/jobs": {"jobs": [{"id": 9}]},
        }
        return httpx.Response(200, json=routes[path])

    client = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: client(**{**kw, "transport": httpx.MockTransport(handler)}))
    app = create_app()
    app.dependency_overrides[get_db] = sessions
    return TestClient(app, base_url=ORIGIN, follow_redirects=False)


def signin(browser, name):
    response = browser.get(PREFIX + "/login")
    params = parse_qs(urlsplit(response.headers["location"]).query)
    assert params["code_challenge_method"] == ["S256"]
    result = browser.get(PREFIX + "/callback", params={"state": params["state"][0], "code": name})
    assert result.headers["location"] == ORIGIN + "/#repositories"
    assert "no-store" in result.headers["cache-control"]


def test_choose_and_forget(browser):
    signin(browser, "alice")
    assert browser.get(PREFIX + "/repositories").json()[0]["full_name"] == "alice/project"
    assert browser.put(PREFIX + "/selection/1", headers=HEADERS).status_code == 200
    assert browser.get(PREFIX + "/me").json()["selected"] == 1
    path = PREFIX + "/repositories/1/runs"
    assert browser.get(path).json()["workflow_runs"] == [{"id": 42}]
    assert browser.get(path + "/42/attempts/1/jobs").json()["jobs"] == [{"id": 9}]
    assert browser.delete(PREFIX + "/selection", headers=HEADERS).status_code == 204
    assert browser.get(PREFIX + "/me").json()["selected"] is None


def test_independent_account_preferences(browser):
    signin(browser, "alice")
    browser.put(PREFIX + "/selection/1", headers=HEADERS)
    assert browser.post(PREFIX + "/logout", headers=HEADERS).status_code == 204
    assert browser.get(PREFIX + "/me").status_code == 401
    signin(browser, "bob")
    assert browser.get(PREFIX + "/me").json()["selected"] is None
    assert browser.put(PREFIX + "/selection/1", headers=HEADERS).status_code == 403
    assert browser.get(PREFIX + "/repositories/1/runs").status_code == 403
    signin(browser, "alice")
    assert browser.get(PREFIX + "/me").json()["selected"] == 1


def test_cancelled_login_and_no_shared_history(browser):
    browser.get(PREFIX + "/login")
    result = browser.get(PREFIX + "/callback?error=access_denied")
    assert "signin=failed" in result.headers["location"]
    assert browser.get(PREFIX + "/me").status_code == 401
    for path in ["ci-runs", "jobs/", "workers/", "webhooks/github"]:
        assert browser.get("/api/v1/" + path).status_code == 404


def test_incomplete_setup_fails_closed(browser, monkeypatch):
    monkeypatch.setattr(settings, "GITHUB_CLIENT_SECRET", "")
    with pytest.raises(ValueError, match="incomplete"):
        create_app()


def test_public_diagnosis(browser, monkeypatch):
    from services.github_actions import GitHubActionsClient, JobLog

    async def log(self, repo, job_id):
        assert (repo, job_id) == ("alice/project", 9)
        return JobLog("FAILED tests/foo.py password=example123456", 40, False)

    monkeypatch.setattr(GitHubActionsClient, "download_job_log", log)
    monkeypatch.setattr(settings, "GROQ_API_KEY", "")
    signin(browser, "alice")
    path = PREFIX + "/repositories/1/jobs/9/diagnosis"
    assert browser.post(path, headers=HEADERS).status_code == 403
    browser.put(PREFIX + "/selection/1", headers=HEADERS)
    assert browser.post(path).status_code == 403
    assert browser.post(path.replace("/9/", "/10/"), headers=HEADERS).status_code == 409
    result = browser.post(path, headers=HEADERS)
    assert result.json()["category"] == "test_failure"
    assert "example123456" not in result.text
    from services import llm

    calls = []

    def analyze(text, category):
        calls.append((text, category))
        return {"provider": "groq", "root_cause": "Test failed", "suggested_fix": "Check fixture"}

    monkeypatch.setattr(llm, "analyze_error", analyze)
    monkeypatch.setattr(settings, "GROQ_API_KEY", "placeholder")
    assert browser.post(path, headers=HEADERS).json()["ai_available"]
    assert not calls
    assert browser.post(path + "?ai=true", headers=HEADERS).json()["ai"]["provider"] == "groq"
    assert calls == [("\n".join(result.json()["evidence"]), "test_failure")]
    signin(browser, "bob")
    browser.put(PREFIX + "/selection/2", headers=HEADERS)
    assert browser.post(path.replace("/1/", "/2/"), headers=HEADERS).status_code == 403


@pytest.mark.parametrize(("fixture", "category", "marker"), [
    ("pytest_failure", "test_failure", "7 == 10"),
    ("npm_eresolve", "dependency_error", "ERESOLVE"),
    ("typescript_error", "lint_type_error", "TS2322"),
    ("job_timeout", "timeout", "maximum execution time"),
])
def test_evidence(fixture, category, marker):
    from pathlib import Path

    from services.diagnosis import diagnose

    result = diagnose((Path(__file__).parent / "fixtures" / (fixture + ".log")).read_text(), "failure")
    assert result["category"] == category
    assert marker in " ".join(result["evidence"])


def test_database_url():
    from models.database import async_url

    options = "?sslmode=require&channel_binding=require"
    assert async_url("postgres://host/db" + options) == "postgresql+psycopg://host/db" + options
    assert async_url("sqlite+aiosqlite:///local.db") == "sqlite+aiosqlite:///local.db"


def test_similarity_abstains_on_noise():
    from services.diagnosis import nearest

    assert nearest(["unrelated output"]) == "unknown"
    assert nearest(["maximum execution time has been exceeded"]) == "timeout"
