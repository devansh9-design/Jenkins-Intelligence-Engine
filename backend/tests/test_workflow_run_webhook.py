"""The workflow_run / ping branches of POST /api/v1/webhooks/github."""

import hashlib
import hmac
import json
import uuid

import pytest
from fastapi.testclient import TestClient

import routers.webhooks as webhooks
from main import app
from tests.helpers import workflow_run

SECRET = "test-secret"
URL = "/api/v1/webhooks/github"


def sign(body: bytes, secret: str = SECRET) -> str:
    return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture
def enqueued(monkeypatch):
    """Capture Celery enqueues instead of talking to a broker."""
    calls = []
    monkeypatch.setattr(webhooks, "enqueue_ci_run_analysis", lambda run_id: calls.append(run_id))
    return calls


def new_run_id() -> int:
    return uuid.uuid4().int % 10**11


def payload(run_id: int, *, action="completed", conclusion="failure", attempt=1):
    return {
        "action": action,
        "workflow_run": workflow_run(run_id, attempt=attempt, conclusion=conclusion),
        "repository": {"full_name": "octo/demo"},
    }


def post(client, body_obj, *, event="workflow_run", delivery=None, signature="auto", body=None):
    body = body if body is not None else json.dumps(body_obj).encode()
    headers = {"X-GitHub-Event": event, "Content-Type": "application/json",
               "X-GitHub-Delivery": delivery or str(uuid.uuid4())}
    if signature == "auto":
        headers["X-Hub-Signature-256"] = sign(body)
    elif signature is not None:
        headers["X-Hub-Signature-256"] = signature
    return client.post(URL, content=body, headers=headers)


def test_ping_returns_ok(client):
    r = post(client, {"zen": "Keep it logically awesome."}, event="ping")
    assert r.status_code == 200 and r.json() == {"ok": True}


def test_unsigned_ping_is_rejected(client):
    assert post(client, {"zen": "x"}, event="ping", signature=None).status_code == 403


def test_failed_run_is_stored_and_queued(client, enqueued):
    run_id = new_run_id()
    r = post(client, payload(run_id))
    assert r.status_code == 202, r.text
    ci_run_id = r.json()["ci_run_id"]
    assert enqueued == [ci_run_id]

    stored = client.get(f"/api/v1/ci-runs/{ci_run_id}").json()
    assert stored["run_id"] == run_id
    assert stored["repo_full_name"] == "octo/demo"
    assert stored["status"] == "received"
    assert stored["head_sha"].startswith("3f2a9c1")


def test_timed_out_run_is_accepted(client, enqueued):
    assert post(client, payload(new_run_id(), conclusion="timed_out")).status_code == 202
    assert len(enqueued) == 1


def test_unsigned_workflow_run_is_rejected(client, enqueued):
    assert post(client, payload(new_run_id()), signature=None).status_code == 403
    assert enqueued == []


def test_wrong_secret_is_rejected(client, enqueued):
    body = json.dumps(payload(new_run_id())).encode()
    assert post(client, None, body=body, signature=sign(body, "wrong")).status_code == 403
    assert enqueued == []


def test_tampered_workflow_run_is_rejected(client, enqueued):
    body = json.dumps(payload(new_run_id())).encode()
    tampered = body.replace(b'"failure"', b'"timed_out"')
    assert post(client, None, body=tampered, signature=sign(body)).status_code == 403
    assert enqueued == []


@pytest.mark.parametrize("action", ["requested", "in_progress"])
def test_non_completed_actions_are_ignored(client, enqueued, action):
    run_id = new_run_id()
    r = post(client, payload(run_id, action=action, conclusion=None))
    assert r.status_code == 200 and r.json()["status"] == "ignored"
    assert enqueued == []


@pytest.mark.parametrize("conclusion", ["success", "cancelled", "skipped"])
def test_non_failure_conclusions_are_ignored(client, enqueued, conclusion):
    run_id = new_run_id()
    r = post(client, payload(run_id, conclusion=conclusion))
    assert r.status_code == 200 and r.json()["status"] == "ignored"
    assert enqueued == []
    runs = client.get("/api/v1/ci-runs", params={"limit": 200}).json()
    assert run_id not in [r["run_id"] for r in runs]


def test_other_events_are_ignored(client, enqueued):
    r = post(client, {"action": "opened"}, event="pull_request")
    assert r.status_code == 200 and r.json()["status"] == "ignored"
    assert enqueued == []


def test_redelivery_does_not_duplicate(client, enqueued):
    run_id = new_run_id()
    delivery = str(uuid.uuid4())
    first = post(client, payload(run_id), delivery=delivery)
    assert first.status_code == 202
    ci_run_id = first.json()["ci_run_id"]

    # Pretend the worker already analysed it, then GitHub redelivers.
    import asyncio
    from models.database import SessionLocal, engine
    from models.domain import CIRun

    async def mark_analysed():
        async with SessionLocal() as db:
            run = await db.get(CIRun, ci_run_id)
            run.status = "analysed"
            await db.commit()
        await engine.dispose()   # don't leave a pooled connection bound to this event loop

    asyncio.run(mark_analysed())

    again = post(client, payload(run_id), delivery=delivery)
    assert again.status_code == 200
    assert again.json() == {"status": "duplicate", "ci_run_id": ci_run_id, "run_status": "analysed"}
    # Same run, new delivery id (e.g. a manual "Redeliver" of a re-sent event).
    third = post(client, payload(run_id))
    assert third.json()["ci_run_id"] == ci_run_id
    assert enqueued == [ci_run_id]          # analysis queued exactly once

    matching = [r for r in client.get("/api/v1/ci-runs", params={"limit": 200}).json() if r["run_id"] == run_id]
    assert len(matching) == 1


def test_rerun_attempt_is_a_new_row(client, enqueued):
    run_id = new_run_id()
    a1 = post(client, payload(run_id, attempt=1)).json()["ci_run_id"]
    a2 = post(client, payload(run_id, attempt=2)).json()["ci_run_id"]
    assert a1 != a2 and enqueued == [a1, a2]


def test_webhook_still_answers_if_queue_is_down(client, monkeypatch):
    def broken(_):
        raise ConnectionError("broker down")

    monkeypatch.setattr(webhooks, "enqueue_ci_run_analysis", broken)
    r = post(client, payload(new_run_id()))
    assert r.status_code == 202


def test_push_event_still_creates_a_job(client):
    body = json.dumps({"ref": "refs/heads/main", "after": "abcdef123", "repository": {"name": "Repo2"}, "commits": []}).encode()
    r = post(client, None, event="push", body=body)
    assert r.status_code == 200 and r.json()["repo_name"] == "Repo2"
