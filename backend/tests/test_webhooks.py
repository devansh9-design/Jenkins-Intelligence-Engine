import hashlib
import hmac
import json

import pytest
from fastapi.testclient import TestClient

from main import app
from routers.webhooks import _count_files_changed, _extract_branch_name

SECRET = "test-secret"

PUSH = {
    "ref": "refs/heads/hotfix/payment-bug",
    "after": "a3f8b2c9d1e0",
    "repository": {"name": "Repo1", "language": "Python"},
    "commits": [
        {"added": ["a.py"], "modified": ["b.py"], "removed": []},
        {"added": [], "modified": ["b.py", "c.py"], "removed": ["d.py"]},
    ],
}


def sign(body: bytes, secret: str = SECRET) -> str:
    return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def post_push(client, body: bytes, signature=None):
    headers = {"X-GitHub-Event": "push", "Content-Type": "application/json"}
    if signature is not None:
        headers["X-Hub-Signature-256"] = signature
    return client.post("/api/v1/webhooks/github", content=body, headers=headers)


def test_signed_push_creates_prioritised_job(client):
    body = json.dumps(PUSH).encode()
    r = post_push(client, body, sign(body))
    assert r.status_code == 200, r.text
    job = r.json()
    assert job["repo_name"] == "Repo1"
    assert job["branch"] == "hotfix/payment-bug"
    assert job["commit_hash"] == "a3f8b2c"
    assert job["files_changed"] == 4
    assert job["status"] == "queued"
    # hotfix (35) + critical repo (25) + small change (5)
    assert job["priority"] == 65


def test_unsigned_push_is_rejected(client):
    assert post_push(client, json.dumps(PUSH).encode()).status_code == 403


def test_wrong_secret_is_rejected(client):
    body = json.dumps(PUSH).encode()
    assert post_push(client, body, sign(body, "wrong")).status_code == 403


def test_tampered_body_is_rejected(client):
    body = json.dumps(PUSH).encode()
    signature = sign(body)
    tampered = body.replace(b"hotfix", b"feature")
    assert post_push(client, tampered, signature).status_code == 403


def test_priority_queue_is_sorted(client):
    for branch in ("feature/a", "main"):
        payload = {"event": "push", "repo": "Repo3", "commit": "abcdef1", "branch": branch}
        assert client.post("/api/v1/webhooks/github", json=payload).status_code == 200
    queue = client.get("/api/v1/jobs/queue").json()
    priorities = [j["priority"] for j in queue]
    assert priorities == sorted(priorities, reverse=True)


@pytest.mark.parametrize(
    "ref, branch",
    [("refs/heads/main", "main"), ("refs/heads/feature/x", "feature/x"), (None, "main"), ("develop", "develop")],
)
def test_extract_branch_name(ref, branch):
    assert _extract_branch_name(ref) == branch


def test_count_files_changed_deduplicates_and_has_minimum_one():
    assert _count_files_changed(PUSH["commits"]) == 4
    assert _count_files_changed([]) == 1
