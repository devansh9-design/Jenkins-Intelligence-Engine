# CI Failure Intelligence

[**Explore live workflows**](https://ci-failure-intelligence.onrender.com/#workflows) · [Try a sample failure](https://ci-failure-intelligence.purpleherb256.chatgpt.site/#demo) · [Benchmark results](https://ci-failure-intelligence.purpleherb256.chatgpt.site/#benchmarks)

A **React, FastAPI and PostgreSQL** dashboard for debugging GitHub Actions. Inspect job steps, classify failed builds and review redacted evidence before requesting an AI explanation.

**Try it without signing in.** Open [Workflows](https://ci-failure-intelligence.onrender.com/#workflows), choose **Failures**, then select a run. The public view shows job steps. Connected users can analyze logs from installed public repositories. The [sample failure](https://ci-failure-intelligence.purpleherb256.chatgpt.site/#demo) shows a diagnosis without requiring an account.

![Failure filter and the failing pagination step on the isolated QA branch](docs/workflows.png)

## A failure you can reproduce

On a separate QA branch, a pagination function returned nine items when a test requested ten. The dashboard identified the failing step and the local classifier labelled the assertion as a test failure. The slice stopped one item early. Changing `items[:size - 1]` to `items[:size]` restored the expected count.

[Failed run](https://github.com/devansh9-design/Jenkins-Intelligence-Engine/actions/runs/49767806179) · [One-line fix and updated test labels](https://github.com/devansh9-design/Jenkins-Intelligence-Engine/commit/3793711) · [Passing run](https://github.com/devansh9-design/Jenkins-Intelligence-Engine/actions/runs/49768089185)

This deliberate failure is included in the repository-wide metrics while it remains among the latest 20 runs. The workflow only runs on `qa/controlled-failure`.

## How the connected dashboard works

```mermaid
flowchart LR
    UI[React dashboard] -->|Public runs| GH[GitHub Actions]
    UI -->|Session cookie| API[FastAPI]
    API -->|App user access| GH
    API --> DB[(PostgreSQL or SQLite)]
    API -->|Failed public jobs| T[Parse and redact]
    T --> R[Rules and similar errors]
    T -->|User requests AI| G[Optional Groq]
```

[Connect a GitHub App](docs/github-app.md) to monitor an installed repository. While the dashboard is open, it checks every three minutes and opens the newest failed run by default. The first failed job gets a local diagnosis. Logs stay out of the account database. AI analysis is optional and requires a configured provider.

The hosted service may take a moment to wake up. The static demo works independently and uses labelled examples.

![Demo showing a failed pagination test, the assertion from the log and a suggested fix](docs/dashboard.png)

## Try the demo

Run these commands with Node 20.19+ on the 20.x line or Node 22.12+.

```bash
cd frontend
npm ci
npm run demo
```

Open the local URL printed by Vite. Choose **example/web** to inspect a React dependency conflict or **example/ui** for TypeScript errors. The examples use [test fixtures](backend/tests/fixtures) and illustrative diagnoses. No GitHub account, AI provider or backend is needed. [Static hosting and connected setup](frontend/README.md)

## What the benchmark measures

The [held-out evaluation](docs/DESIGN-phase1.md#measured-accuracy-held-out-december-2026) covers **53 failed jobs across five repositories**. All 39 explicit rule predictions matched the labels. The rules abstained on 14 jobs. Reviewers judged 36 of 53 Ollama root causes correct.

Two pytest failures repeated across a test matrix account for 38 jobs. Excluding pytest, the rules matched 7 of 15 labels including unknowns, and Ollama identified 10 of 15 causes. The Benchmarks view shows the per-repository breakdown.

> **What is real and what is simulated.**
> **Real:** `workflow_run` webhook intake with HMAC verification, log download from the GitHub API (302 redirect, last 10 MB kept, retries, rate-limit backoff), Actions log parsing, secret redaction, rule classification, LLM analysis, the backfill CLI and the "CI failures" dashboard panel.
> **Still simulated (until Phase 2):** the build runners. Simulator jobs step through checkout → build → test with fixed delays, about 20% fail at random with a sample log, and worker CPU and memory figures are random. Fake pushes are only generated when `SIMULATION_MODE=true`, and the Simulator tab shows whether automatic pushes are on. No Jenkins server is involved.

## How it works

```mermaid
flowchart LR
    GH["GitHub workflow_run<br/>(signed webhook)"] -->|"store CIRun, 202"| API["FastAPI<br/>/webhooks/github"]
    CLI["backfill CLI"] --> AN
    API --> Q["Celery task"] --> AN["fetch logs → parse → redact<br/>→ classify → LLM"]
    AN <-->|"jobs API, 302 → log storage"| GHA["GitHub REST API"]
    AN --> DB[("SQLite / Postgres")]
    SIM["Celery beat<br/>(SIMULATION_MODE only)"] --> DB
    DB --> UI["React dashboard<br/>(polls the API)"]
```

1. **Intake.** `POST /api/v1/webhooks/github` checks the HMAC-SHA256 signature in `X-Hub-Signature-256` against `WEBHOOK_SECRET` for every request that carries `X-GitHub-Event` (constant-time comparison; unsigned or tampered requests get `403`). Then:
   - `ping` → `200 {"ok": true}`
   - `workflow_run` with `action=completed` and `conclusion` `failure` or `timed_out` → a `CIRun` row is stored, an analysis task is queued, and the endpoint returns `202` without waiting on GitHub or the LLM
   - `push` → a simulator job (existing behaviour)
   - anything else → `200`, ignored, nothing stored
2. **Idempotency.** GitHub redelivers. A run is unique on `(repo, run_id, run_attempt)` and keeps its first `X-GitHub-Delivery` id, so a redelivery returns the existing row. The Celery task claims a run with one atomic `UPDATE … WHERE status='received'`, so the logs are fetched and the LLM is called at most once per run attempt.
3. **Logs.** `services/github_actions.py` lists the attempt's jobs, keeps those that ended in `failure`/`timed_out`, and downloads each log. GitHub answers with a `302` to a short-lived storage URL, which is fetched **without** the token, streamed, and only its last 10 MB is kept, since that is where the failing step and its errors are. Reading stops at 200 MB. 5xx responses and timeouts are retried 3 times with exponential backoff; `Retry-After` and `X-RateLimit-Reset` are respected; expired logs (`404`/`410`) are recorded on the job instead of crashing the task.
4. **Parsing.** `parse_actions_log` strips BOMs, timestamps and ANSI codes, splits the log into steps on `##[group]Run …` markers and builds an excerpt of at most 8 KB: the `##[error]` lines, about 30 lines of context before the first one, the start of the failed step, and failure-looking lines from the part in between.
5. **Classification.** `backend/rules.yaml` holds **9 categories and 63 plain-text patterns**: `timeout`, `out_of_memory`, `dependency_error`, `test_failure`, `lint_type_error`, plus the simulator's original `env_issue`, `flaky_test`, `syntax_error` and `build_failure`. The first matching rule wins, so specific rules come before generic ones.
6. **LLM analysis (free providers only).** `redact()` masks tokens, keys, URL credentials and `password=…` values first. The excerpt goes to Groq's free tier (Llama 3.1 8B), then, if Groq is not configured, fails or returns something invalid, to a local [Ollama](https://ollama.com) model, then to a fixed "review the logs manually" message. Every answer is validated against `{root_cause, suggested_fix, confidence: low|medium|high}`, and the provider that answered is stored with it.
7. **Dashboard.** The React app polls the API. The "CI failures" panel shows repo, workflow, branch, short SHA, failed step, tag, an expandable root cause and fix, and a link to the run on GitHub. Expand a job to load its log excerpt on demand. The Simulator tab has separate counts, pipeline, queue and workers.

For the design reasoning, see [docs/DESIGN-phase1.md](docs/DESIGN-phase1.md).

## API

| Method | Path | Purpose |
| --- | --- | --- |
| `POST` | `/api/v1/webhooks/github` | GitHub webhooks (signed): `ping`, `workflow_run`, `push`; or the simulator's simple payload |
| `GET` | `/api/v1/ci-runs?limit=&repo=&tag=` | Real failed runs, newest first, with their failed jobs |
| `GET` | `/api/v1/ci-runs/{id}` | One run with its failed jobs and log excerpts |
| `GET` | `/api/v1/status` | `{"simulation_mode": bool}` |
| `POST` | `/api/v1/webhooks/trigger` | Create a simulator job by hand (local testing only, unauthenticated) |
| `GET` | `/api/v1/jobs`, `/api/v1/jobs/queue` | Simulator jobs and the priority queue |
| `GET` | `/api/v1/workers/` | Simulator worker nodes |

## Running it locally

Needs Python 3.11+ and Node 20.19+ (20.x) or 22.12+. By default everything runs on SQLite, so Redis is optional.

```bash
# Backend
cd backend
python -m venv venv && source venv/bin/activate   # Windows: .\venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env          # set GITHUB_TOKEN; optionally GROQ_API_KEY / Ollama
python init_db.py             # creates the database and 4 simulator worker nodes
uvicorn main:app --reload --port 8000
```

In more terminals, from `backend/` with the venv active:

```bash
celery -A core.celery_app worker -l info -P threads   # runs webhook analyses (and simulator builds)
celery -A core.celery_app beat -l info                # scheduler tick; fake pushes only if SIMULATION_MODE=true
```

and from `frontend/`:

```bash
npm ci && npm run dev    # http://localhost:5173
```

### LLM setup (free)

- **Groq:** create a free API key at console.groq.com and set `GROQ_API_KEY`.
- **Ollama (fully local, no key):** install Ollama, run `ollama pull llama3.2:3b`, and keep `OLLAMA_URL=http://localhost:11434`.
- With neither, every analysis gets the fixed fallback message, and the rule tag still works. Use `--no-llm` in the CLI to skip the LLM entirely.

## Try it on real failures

### (a) Backfill CLI: any public repo, no webhook needed

Create a fine-grained token (GitHub → Settings → Developer settings → Fine-grained tokens) with **Actions: read**, put it in `backend/.env` as `GITHUB_TOKEN`, then from `backend/`:

```bash
python -m scripts.backfill_failed_runs --repo pydantic/pydantic --limit 5 --no-llm
python -m scripts.backfill_failed_runs --repo <you>/Truck-Flow --limit 20 --export data/benchmark/runs.jsonl
```

It lists recent failed and timed-out runs (`GET /repos/{o}/{r}/actions/runs?status=failure` and `?status=timed_out`, merged newest first) and sends each one through the same code path as the webhook task. Results land in the database (and on the dashboard). `--export` writes one JSON line per failed job; the format is described in [backend/data/benchmark/README.md](backend/data/benchmark/README.md). Exports are git-ignored. Runs that were already analysed are not fetched or sent to the LLM again.

To measure the rules and the LLM, label the exported jobs and run `python -m scripts.score_benchmark --labels data/benchmark/labels.jsonl data/benchmark/*.jsonl` (see the benchmark README). On 53 held-out jobs from five public repos the rules were right every time they fired but missed 14 jobs, and Ollama's root cause was judged correct for 36; details and the per-repo breakdown are in [docs/DESIGN-phase1.md](docs/DESIGN-phase1.md#measured-accuracy-held-out-december-2026).

### (b) Webhook on your own repo, e.g. Truck-Flow

`Truck-Flow` has a GitHub Actions `CI` workflow, so every failed run there can be analysed live.

1. Expose the backend: `ngrok http 8000`.
2. In the Truck-Flow repo: **Settings → Webhooks → Add webhook**
   - Payload URL: `https://<your-ngrok-host>/api/v1/webhooks/github`
   - Content type: `application/json`
   - Secret: the same value as `WEBHOOK_SECRET` in `backend/.env`
   - Events: **Let me select individual events → Workflow runs** (untick Pushes)
3. GitHub sends a `ping` right away; the webhook page should show a green tick (`200`).
4. Push a commit that breaks CI. When the run completes, the webhook gets `202`, the Celery worker fetches and analyses the logs, and the failure appears in the "CI failures" panel.

Only select **Workflow runs**. A `push` event still creates a simulated build job (the simulator's behaviour), which is not what you want on a real repo.

## Tests

```bash
cd backend && pip install -r requirements.txt -r requirements-dev.txt && ruff check . && pytest -q
```

There are 181 backend tests and none of them use the network: GitHub is an `httpx.MockTransport` and the LLM is stubbed. They cover priority scoring, HMAC verification and the simulator webhook (the original 41), and for Phase 1: the `workflow_run` webhook (signed, unsigned, tampered, ignored actions and conclusions, `202`, redelivery idempotency), the log client (302 follow without the token, 10 MB cap, retries on 502, 404/410, rate-limit backoff), `parse_actions_log` on realistic fixtures (pytest failure, npm ERESOLVE, TypeScript errors, job timeout), classifier rules and their order, `redact()`, the LLM output contract and fallback chain, the backfill CLI with `--export`, the `ci-runs` API and the `SIMULATION_MODE` beat schedule. GitHub Actions runs them on pull requests and pushes to main, together with `ruff check` (rules pinned in `backend/ruff.toml`) and frontend lint, Playwright checks and builds. [Run the frontend checks locally](frontend/README.md).

## Tech stack

FastAPI · SQLAlchemy (async) · Celery · httpx · PostgreSQL / SQLite (Redis optional) · Pydantic · Groq (free tier) · Ollama · React 19 · Vite · pytest · GitHub Actions
