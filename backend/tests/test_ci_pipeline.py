"""analyse_ci_run (the shared webhook/CLI path) and the LLM output contract."""

import asyncio
from types import SimpleNamespace

import pytest

from services import llm
from services.ci_analysis import analyse_ci_run, get_or_create_run, load_run, run_fields
from tests.helpers import FakeGitHub, fixture_log, gh_job, make_session_factory, stub_analyzer, workflow_run


def run(coro):
    return asyncio.run(coro)


def fake_github() -> FakeGitHub:
    return FakeGitHub(
        jobs={100: [gh_job(1, "test", "Run pytest -q"), gh_job(2, "web", "Run npm install"),
                    gh_job(3, "e2e", "Run ./scripts/integration.sh", "timed_out")]},
        logs={1: fixture_log("pytest_failure.log"), 2: fixture_log("npm_eresolve.log"), 3: 410},
    )


async def stored_run(tmp_path, **kwargs):
    factory = await make_session_factory(tmp_path / "ci.db")
    async with factory() as db:
        run_row, _ = await get_or_create_run(db, run_fields(workflow_run(100)), **kwargs)
    return factory, run_row.id


def test_analyses_each_failed_job(tmp_path):
    calls = []

    async def go():
        factory, ci_run_id = await stored_run(tmp_path)
        async with factory() as db, fake_github().client() as gh:
            await analyse_ci_run(db, ci_run_id, gh, analyzer=stub_analyzer(calls))
        async with factory() as db:
            return await load_run(db, ci_run_id)

    result = run(go())
    assert result.status == "analysed"
    assert result.analysed_at is not None
    jobs = {j.job_id: j for j in result.failed_jobs}
    assert jobs[1].failed_step == "Run pytest -q"
    assert jobs[1].failure_tag == "test_failure"
    assert jobs[1].ai_analysis["provider"] == "stub"
    assert jobs[2].failure_tag == "dependency_error"
    assert len(jobs[1].log_excerpt.encode()) <= 8192
    assert jobs[1].log_bytes > 0
    # The pytest fixture echoes a ghp_ token: it must not be stored or sent to the LLM.
    assert "ghp_" not in jobs[1].log_excerpt
    assert all("ghp_" not in c for c in calls)
    # Expired logs are recorded, not raised.
    assert "410" in jobs[3].error_message and jobs[3].log_excerpt is None
    assert "410" in result.error_message
    assert len(calls) == 2


def test_all_logs_expired_marks_run_error(tmp_path):
    fake = FakeGitHub(jobs={100: [gh_job(1, "test", "Run pytest -q")]}, logs={1: 404})

    async def go():
        factory, ci_run_id = await stored_run(tmp_path)
        async with factory() as db, fake.client() as gh:
            return await analyse_ci_run(db, ci_run_id, gh, use_llm=False)

    result = run(go())
    assert result.status == "error" and "404" in result.error_message


def test_no_llm_skips_analysis(tmp_path):
    calls = []

    async def go():
        factory, ci_run_id = await stored_run(tmp_path)
        async with factory() as db, fake_github().client() as gh:
            await analyse_ci_run(db, ci_run_id, gh, use_llm=False, analyzer=stub_analyzer(calls))
        async with factory() as db:
            return await load_run(db, ci_run_id)

    result = run(go())
    assert calls == [] and all(j.ai_analysis is None for j in result.failed_jobs)
    assert {j.failure_tag for j in result.failed_jobs if j.log_excerpt} == {"test_failure", "dependency_error"}


def test_second_analysis_is_skipped(tmp_path):
    calls = []

    async def go():
        factory, ci_run_id = await stored_run(tmp_path)
        async with factory() as db, fake_github().client() as gh:
            first = await analyse_ci_run(db, ci_run_id, gh, analyzer=stub_analyzer(calls))
            second = await analyse_ci_run(db, ci_run_id, gh, analyzer=stub_analyzer(calls))
        return first, second

    first, second = run(go())
    assert first is not None and second is None
    assert len(calls) == 2                   # the LLM ran once per job, not twice


def test_crash_marks_run_error_instead_of_sticking(tmp_path):
    def boom(excerpt, tag):
        raise RuntimeError("bad parse")

    async def go():
        factory, ci_run_id = await stored_run(tmp_path)
        async with factory() as db, fake_github().client() as gh:
            return await analyse_ci_run(db, ci_run_id, gh, analyzer=boom)

    result = run(go())
    assert result.status == "error" and "bad parse" in result.error_message


def test_same_delivery_id_returns_existing_row(tmp_path):
    async def go():
        factory = await make_session_factory(tmp_path / "d.db")
        async with factory() as db:
            a, created_a = await get_or_create_run(db, run_fields(workflow_run(5)), delivery_id="d-1")
            b, created_b = await get_or_create_run(db, run_fields(workflow_run(5)), delivery_id="d-1")
            return a.id, created_a, b.id, created_b

    a, created_a, b, created_b = run(go())
    assert (a, created_a, created_b) == (b, True, False)


# ── LLM contract (no network: both providers are stubbed) ─────────────────────

def groq_returning(text):
    def create(**kwargs):
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=text))])
    return SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))


GOOD = '{"root_cause": "lockfile out of date", "suggested_fix": "run npm install", "confidence": "High"}'


@pytest.fixture
def providers(monkeypatch):
    monkeypatch.setattr(llm.settings, "GROQ_API_KEY", "test")
    monkeypatch.setattr(llm.settings, "OLLAMA_URL", "http://ollama.invalid")
    sent = []

    def set_ollama(answer):
        def chat(prompt):
            sent.append(prompt)
            if isinstance(answer, Exception):
                raise answer
            return answer
        monkeypatch.setattr(llm, "_ollama_chat", chat)

    return set_ollama, sent


def test_groq_answer_is_validated_and_tagged(monkeypatch, providers):
    set_ollama, _ = providers
    monkeypatch.setattr(llm, "groq_client", groq_returning(GOOD))
    set_ollama(AssertionError("should not be called"))
    out = llm.analyze_error("npm ERR!", "dependency_error")
    assert out == {"root_cause": "lockfile out of date", "suggested_fix": "run npm install",
                   "confidence": "high", "provider": "groq"}


@pytest.mark.parametrize("bad", ['{"root_cause": "x"}', "not json", '{"root_cause": "x", "suggested_fix": "y", "confidence": "certain"}', None])
def test_invalid_groq_answer_falls_back_to_ollama(monkeypatch, providers, bad):
    set_ollama, _ = providers
    monkeypatch.setattr(llm, "groq_client", groq_returning(bad))
    set_ollama("Sure! " + GOOD)
    assert llm.analyze_error("log", "unknown")["provider"] == "ollama"


def test_both_providers_failing_gives_fixed_message(monkeypatch, providers):
    set_ollama, _ = providers

    def explode(**kwargs):
        raise ConnectionError("down")

    monkeypatch.setattr(llm, "groq_client", SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=explode))))
    set_ollama(ConnectionError("no ollama"))
    out = llm.analyze_error("log", "unknown")
    assert out["provider"] == "fallback" and out["confidence"] == "low"
    assert out["suggested_fix"] == "Review the logs manually."


def test_without_groq_key_goes_straight_to_ollama(monkeypatch, providers):
    set_ollama, _ = providers
    monkeypatch.setattr(llm.settings, "GROQ_API_KEY", "")
    monkeypatch.setattr(llm, "groq_client", groq_returning(AssertionError))
    set_ollama(GOOD)
    assert llm.analyze_error("log", "unknown")["provider"] == "ollama"


def test_prompt_is_redacted(monkeypatch, providers):
    set_ollama, sent = providers
    monkeypatch.setattr(llm.settings, "GROQ_API_KEY", "")
    set_ollama(GOOD)
    llm.analyze_error("export API_KEY=supersecretvalue123\nghp_abcdefghijklmnopqrstuvwxyz0123456789", "env_issue")
    assert "supersecretvalue123" not in sent[0] and "ghp_" not in sent[0]


def test_step_list_fix_is_joined():
    # llama3.2:3b answered with a list of steps when asked for a "step-by-step" fix.
    raw = '{"root_cause": "lock file out of sync", "suggested_fix": ["Run npm install", "Commit package-lock.json"], "confidence": "high"}'
    assert llm.parse_analysis(raw)["suggested_fix"] == "1. Run npm install\n2. Commit package-lock.json"
    single = '{"root_cause": "x", "suggested_fix": ["Run npm install"], "confidence": "low"}'
    assert llm.parse_analysis(single)["suggested_fix"] == "Run npm install"
    assert llm.parse_analysis('{"root_cause": "x", "suggested_fix": [1, 2], "confidence": "low"}') is None


def test_ollama_request_constrains_output_to_the_schema(monkeypatch):
    sent = {}

    def fake_post(url, json, timeout):
        sent.update(url=url, body=json)
        return SimpleNamespace(raise_for_status=lambda: None, json=lambda: {"message": {"content": GOOD}})

    monkeypatch.setattr(llm.settings, "OLLAMA_URL", "http://ollama.invalid/")
    monkeypatch.setattr(llm.httpx, "post", fake_post)
    assert llm._ollama_chat("prompt") == GOOD
    assert sent["url"] == "http://ollama.invalid/api/chat"
    assert sent["body"]["format"]["required"] == ["root_cause", "suggested_fix", "confidence"]
    assert sent["body"]["stream"] is False


def test_oversized_log_is_analysed_from_its_end(tmp_path):
    # 2,000 lines of noise, then the pytest failure: with a 6 KB cap only the end is kept.
    noise = "".join(f"2026-12-09T06:00:00.0000000Z noise line {i}\n" for i in range(2000))
    fake = FakeGitHub(jobs={100: [gh_job(1, "test", "Run pytest -q")]},
                      logs={1: noise + fixture_log("pytest_failure.log").split("\n", 1)[1]})

    async def go():
        factory, ci_run_id = await stored_run(tmp_path)
        async with factory() as db, fake.client(max_log_bytes=6000) as gh:
            await analyse_ci_run(db, ci_run_id, gh, use_llm=False)
        async with factory() as db:
            return await load_run(db, ci_run_id)

    result = run(go())
    job = result.failed_jobs[0]
    assert result.status == "analysed"
    assert job.failure_tag == "test_failure"
    assert job.log_bytes <= 6000
    assert job.error_message.startswith("log was ") and "analysed the last" in job.error_message
