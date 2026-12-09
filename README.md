# Jenkins Log Intelligence Engine

A CI/CD scheduling simulator with automatic failure analysis. Git pushes, either real GitHub webhooks or simulated ones, become build jobs. Each job gets a priority score, waits in a priority queue and runs on a worker that matches its language. When a build fails, the engine classifies the log and asks an LLM for a likely root cause and fix.

> **What is real and what is simulated.** Webhook intake, HMAC verification, priority scoring, queueing, worker matching, log classification and LLM analysis are all real code. The builds themselves are **simulated**: workers step through checkout → build → test with fixed delays, about 20% of builds fail at random with a sample log, and worker CPU and memory figures are random. No Jenkins server is involved.

## How it works

```mermaid
flowchart LR
    GH["GitHub push<br/>(signed webhook)"] --> API["FastAPI<br/>/webhooks/github"]
    SIM["Celery beat<br/>(simulated pushes)"] --> DB
    API --> DB[("SQLite / Postgres<br/>jobs + workers")]
    DB --> SCH["Scheduler<br/>every 5 s"]
    SCH --> W["Celery workers<br/>(language-matched)"]
    W -->|failed build| CL["YAML rule classifier"] --> LLM["Groq Llama 3.1<br/>→ Claude fallback"]
    DB --> UI["React dashboard<br/>(polls the API)"]
```

1. **Intake.** `POST /api/v1/webhooks/github` accepts GitHub `push` events. Every request carrying `X-GitHub-Event` must be signed with `WEBHOOK_SECRET`: the HMAC-SHA256 signature in `X-Hub-Signature-256` is checked with a constant-time comparison, and unsigned or tampered requests get `403`. The branch, short commit hash and the number of distinct files changed are read from the payload.
2. **Priority.** `services/priority.py` gives every job a deterministic 0–100 score:

   | Factor | Points |
   | --- | --- |
   | Branch type | main/master 40, hotfix 35, release 30, develop 20, feature 10, other 5 |
   | Repo criticality | critical 25, standard 15, low 5 (unknown repo 10) |
   | Change size | > 50 files 15, > 10 files 10, otherwise 5 |
   | Failure streak on that repo + branch | 5 per consecutive failure, capped at 15 |

3. **Scheduling.** Every 5 seconds the scheduler takes queued jobs in priority order (oldest first on ties) and gives each one to an idle worker with the same language, or to any idle worker if no specialist is free.
4. **Failure analysis.** A failed log has ANSI codes and timestamps stripped and is matched against `backend/rules.yaml` (4 categories, 12 patterns: `env_issue`, `flaky_test`, `syntax_error`, `build_failure`). The error block plus 5 lines of context goes to Groq (Llama 3.1 8B) for a JSON root cause and fix. If Groq fails, the engine falls back to Claude, and then to a fixed "review the logs manually" message.
5. **Dashboard.** The React app polls the API and shows the pipeline, the priority queue, the workers and the AI analysis of failed builds.

## API

| Method | Path | Purpose |
| --- | --- | --- |
| `POST` | `/api/v1/webhooks/github` | GitHub push webhook (signed), or the simulator's simple payload |
| `POST` | `/api/v1/webhooks/trigger` | Create a job by hand (local testing only, unauthenticated) |
| `GET` | `/api/v1/jobs` | Recent jobs |
| `GET` | `/api/v1/jobs/queue` | Queued jobs, highest priority first |
| `GET` | `/api/v1/workers/` | Worker nodes and their status |

## Running it locally

Needs Python 3.11+ and Node 18+. By default everything runs on SQLite, so Redis is optional.

```bash
# Backend
cd backend
python -m venv venv && source venv/bin/activate   # Windows: .\venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env          # add GROQ_API_KEY / ANTHROPIC_API_KEY for LLM analysis
python init_db.py             # creates the database and 4 worker nodes
uvicorn main:app --reload --port 8000
```

In three more terminals, from `backend/` with the venv active:

```bash
celery -A core.celery_app worker -l info -P threads   # workers
celery -A core.celery_app beat -l info                # simulated pushes + scheduler tick
```

and from `frontend/`:

```bash
npm install && npm run dev    # http://localhost:5173
```

### Real GitHub webhooks (optional)

1. Set `WEBHOOK_SECRET`, `GITHUB_USERNAME`, `GITHUB_PAT` and a public `NGROK_URL` in `backend/.env`.
2. Run `python github_setup.py`. It creates the demo repos and registers a push webhook signed with your secret.

## Tests

```bash
cd backend && pip install -r requirements-dev.txt && pytest -q
```

There are 41 tests covering priority scoring and its boundaries, log classification and parsing, HMAC verification (valid, missing, wrong secret, tampered body), webhook payload parsing and the order of the priority queue. GitHub Actions runs them on every push, together with the frontend lint and build.

## Tech stack

FastAPI · SQLAlchemy (async) · Celery · SQLite (Redis optional) · Pydantic · Groq · Anthropic · React 19 · Vite · pytest · GitHub Actions
