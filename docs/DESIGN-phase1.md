# Phase 1 design: analysing real GitHub Actions failures

Phase 1 replaces the simulator's hard-coded failure logs with real ones. A failed GitHub Actions run reaches us through a webhook (or the backfill CLI); we download each failed job's log, find the failing step, and attach a rule tag and an LLM explanation. The build runners themselves are still simulated (Phase 2).

## Request flow

```
GitHub ──workflow_run (signed)──▶ POST /api/v1/webhooks/github
                                    1. verify HMAC-SHA256 (403 if bad)
                                    2. completed + failure/timed_out?  no → 200 ignored
                                    3. INSERT ci_runs (status=received)  duplicate → 200
                                    4. analyse_ci_run_task.delay(id)
                                    5. 202 Accepted
Celery worker ─▶ analyse_ci_run(id)
                    claim: UPDATE ci_runs SET status='fetching' WHERE id=? AND status='received'
                    GET /repos/{o}/{r}/actions/runs/{id}/attempts/{n}/jobs   (keep failure/timed_out)
                    for each failed job:
                       GET /actions/jobs/{job}/logs ─302─▶ storage URL (no token), stream, keep last 10 MB
                       parse_actions_log → excerpt ≤ 8 KB → redact → classify (rules.yaml)
                       analyze_error → Groq free tier → local Ollama → fixed message
                    status = analysed | error, analysed_at = now
React ─poll every 3 s─▶ GET /api/v1/ci-runs
```

The backfill CLI (`scripts/backfill_failed_runs.py`) lists failed and timed-out runs with `GET /actions/runs?status=failure` and `?status=timed_out` (GitHub filters one conclusion per request; the two lists are merged newest first), inserts them with the same `get_or_create_run`, and calls the same `analyse_ci_run`. Rows look the same whichever way they arrived.

## Why the webhook returns 202 and hands off to Celery

GitHub gives a webhook delivery 10 seconds. After that it records a timeout, and redeliveries are manual. Analysing one run means several GitHub API calls, megabytes of log download and one LLM call per failed job: easily 10–60 s, and unbounded when GitHub rate-limits us or the LLM is slow. So the request does only the cheap, local work (verify, validate, one INSERT, one enqueue) and answers `202 Accepted`, which means "received, processing later". The slow work runs in a Celery worker that can retry and back off without holding a connection open.

If the broker is down, the row is still stored as `received` and the webhook still returns 202. A redelivery of that run re-enqueues it (only while it is still `received`), and the CLI can also pick it up.

## Idempotency

The same event can arrive more than once (the "Redeliver" button, scripted redelivery of failed deliveries, two webhooks pointing at us), and the CLI can see a run the webhook already stored. Three layers keep that harmless:

1. **Natural key.** `UNIQUE(repo_full_name, run_id, run_attempt)`. A re-run of a workflow is a new attempt and deliberately a new row: its logs differ.
2. **Delivery id.** The first `X-GitHub-Delivery` GUID is stored (unique). A redelivery is found by either key and returns `200 {"status": "duplicate"}`. Two concurrent deliveries can both pass the SELECT, but only one INSERT survives the unique constraint; the loser catches `IntegrityError` and re-reads the row.
3. **Atomic claim.** The worker starts with `UPDATE … SET status='fetching' WHERE id=? AND status='received'` and continues only if exactly one row changed. A task delivered twice by Celery, or enqueued twice, still fetches logs and calls the LLM once. Any unexpected exception moves the run to `error`, so it never stays stuck in `fetching`.

## Log downloads: 302 redirects and size caps

`GET /repos/{o}/{r}/actions/jobs/{id}/logs` does not return the log. It returns `302` with a pre-signed, short-lived URL on Azure blob storage. The client:

- calls the API with `follow_redirects=False`, then fetches the `Location` with a **second HTTP client that has no Authorization header**. The pre-signed URL already authorises the download, and the token should only ever go to `api.github.com`.
- **streams** the body through a sliding window that keeps only the last 10 MB, so memory stays bounded however large the log is. The window is cut at the next full line. Reading stops at 200 MB, so a runaway log cannot tie up a worker. It records `log_bytes` (bytes kept), plus a note when the start was dropped or the download stopped early.
- retries 5xx and timeouts 3 times with exponential backoff (1 s, 2 s, 4 s). On `429`, or `403` with `X-RateLimit-Remaining: 0`, it sleeps for `Retry-After` or until `X-RateLimit-Reset`. If the reset is more than 60 s away it gives up with `RateLimited` instead of blocking a worker for an hour. A plain `403` (missing permission) is not retried.
- treats `404`/`410` (GitHub keeps logs for 90 days by default; pre-signed URLs expire) as `LogsUnavailable`. That is recorded on the job, and the run becomes `error` only if no job could be analysed.

Trade-off: keeping the end means the start of a very large log is lost, but the error is almost always near the end, and the failing step's name comes from the jobs API anyway. Large logs are the exception: real failed jobs in testing were 6 KB–400 KB. A log over 200 MB is analysed from the 10 MB before the point where reading stopped, which may miss the error; the job's note says so.

## Excerpts

An LLM does not need 400 KB of log, and the prompt must stay small for free-tier limits. The parser strips timestamps, ANSI codes and BOMs, splits steps on `##[group]Run …`, and keeps (≤ 8 KB):

- every `##[error]` line (deduplicated),
- about 30 lines before the first one, never reaching back into the previous step,
- the first 12 lines of the failed step and up to 15 failure-looking lines from the part in between.

The last rule came from real data: `npm ci` prints its cause, then about 70 lines of usage text; pre-commit prints `Lint....Failed` about 190 lines before `##[error]`. With a 30-line window alone, both were tagged `unknown`.

## Redaction

GitHub masks registered secrets as `***`, but logs still leak values that were never registered: tokens echoed by scripts, `https://user:pass@host` remotes, `password=…` on a command line. `redact()` runs on every excerpt before it is stored, exported or sent to an LLM. It masks known token shapes (GitHub `ghp_`/`github_pat_`, AWS `AKIA`, Slack, `sk-`, Groq `gsk_`, npm, JWTs, PEM private keys), `Authorization:` headers, URL credentials, and any `key=value` / `key: value` whose key contains password, secret, token, api_key and similar. It prefers false positives (masking a harmless `tokenizer=…`) over leaks. It is pattern-based, so it reduces risk but is not a guarantee, which is one reason exports stay out of git.

## Rules vs LLM

| | Rules (`rules.yaml`) | LLM |
| --- | --- | --- |
| Cost / latency | free, microseconds | free tier or local, seconds |
| Determinism | same input, same tag; easy to test | varies; validated with Pydantic |
| Output | one category | root cause + fix in prose |
| Failure mode | `unknown` on new formats | plausible but wrong; rate limits |

They are complementary. Rules give a cheap, testable category for filtering and dashboards (`?tag=test_failure`), and the tag is passed into the prompt as a hint. The LLM explains *why*. Rules are plain text, not regex, and the first match wins, so order goes from specific to generic (a pytest log contains `AssertionError`, but `FAILED tests/` must win). Running the CLI on real repos showed that bare tool names are bad patterns: `mypy` matched an aggregator job that merely listed a `test-mypy` job, so rules now match tool output or invocations (`run mypy`, `files (checked`). Phase 3 uses the `--export` JSONL to label real failures and measure both accuracies instead of guessing.

Only free providers are used: Groq's free tier, then a local Ollama model, then a fixed message. Any answer that does not validate as `{root_cause, suggested_fix, confidence ∈ low|medium|high}` counts as a failure and moves to the next provider. The stored analysis records which provider answered.

Validation caught a real problem on the first live run with a local `llama3.2:3b`. The analysis of a Truck-Flow failure was correct, but `suggested_fix` came back as a list of steps (the prompt asks for a "step-by-step" fix), so it was rejected and replaced by the fixed message. There were two fixes: Ollama now receives the JSON schema as its `format`, which constrains decoding to the expected shape, and a list of string steps is joined into numbered lines for any provider. After that, all four live jobs tried (Truck-Flow and encode/httpx) got valid analyses, at about 8 s per job on a laptop CPU.

## Measured accuracy (held-out, December 2026)

53 failed jobs from 5 repos that were **not** used to write the rules (pytest-dev/pytest, pallets/flask, vitejs/vite, python-poetry/poetry, prettier/prettier; the 3 most recent failed runs of each). Labels were drafted per job and reviewed by hand; the LLM was Ollama `llama3.2:3b`. Scored with `scripts/score_benchmark.py`.

| | Rules | Ollama root cause judged correct |
| --- | --- | --- |
| All 53 jobs | 45/53 (85%) | 36/53 (68%) |
| Excluding pytest (15 jobs) | 7/15 | 10/15 |

- When a rule fired it was right (39/39); no rule fired on 14 of the 53 jobs. Every rule mistake was a miss, never a wrong tag.
- The totals flatter the rules: 38 of the jobs are two pytest failures repeated across its test matrix. The per-repo results are the honest picture: pytest 38/38, prettier 5/5, flask 1/3, poetry 1/4, vite 0/3.
- Rule misses: Dependabot "security update not possible", a dev-version dependency breaking flask's test imports, Vitest's "unhandled error" and "Failed Tests" output, and a pytest-xdist job whose log only shows `##[error]<test name>`.
- The LLM's usual mistake is blaming a warning that happens to be in the log (deprecations, `EncodingWarning`) instead of the failing test; a few answers name the wrong test or invent a cause.

The rules were then extended for the misses, so these 53 jobs are no longer a held-out set; a new number needs fresh repos.

## Likely interview questions

1. **Why not do the analysis inside the webhook request?**
   GitHub times out deliveries after 10 s, and analysis takes longer and depends on two external services. Returning 202 after a durable INSERT decouples receiving from processing. The queue also absorbs bursts (one real pydantic run had 38 failed jobs, each a separate log download) and gives us retries.

2. **How do you avoid analysing the same run twice?**
   A unique key on (repo, run_id, attempt), the stored delivery id, and an atomic compare-and-set (`UPDATE … WHERE status='received'`) as the worker's claim. The database, not application code, decides who wins a race.

3. **What happens if GitHub is down or rate-limiting you?**
   5xx and timeouts get 3 retries with exponential backoff. Rate limits are honoured via `Retry-After`/`X-RateLimit-Reset`, up to 60 s; beyond that the run is marked `error` with the reason rather than tying up a worker. Expired logs are a recorded outcome, not an exception.

4. **Why two HTTP clients for one download?**
   The log URL is a pre-signed redirect to another host. Forwarding the bearer token there would leak a credential to a third party for no benefit. Separate clients make "the token only goes to api.github.com" a structural guarantee rather than a header-stripping detail.

5. **How would you know whether the classifier or the LLM is any good?**
   By measuring on repos the rules were not written against. The backfill `--export` produces a JSONL of real failures with the rule tag and LLM output side by side; a separate labels file records the correct category and whether the LLM's root cause was right, and `scripts/score_benchmark.py` reports accuracy, coverage, per-tag precision/recall and a per-repo breakdown. On 53 held-out jobs the rules were never wrong when they fired but missed 14 jobs, and the local 3B model's root cause was right about two times in three (see "Measured accuracy"). The per-repo view matters: one project's test matrix can repeat a single failure dozens of times.
