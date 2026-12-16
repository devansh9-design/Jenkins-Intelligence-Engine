# CI Failure Intelligence dashboard

Run `npm ci` with Node 20.19+ on the 20.x line or Node 22.12+.

- **Standalone demo** — `npm run demo` serves three illustrative failures and the benchmark report. No backend or account is required.
- **Connected dashboard** — `npm run dev` connects to `http://localhost:8000/api/v1` by default. See the [backend setup](../README.md#running-it-locally).
- **Frontend checks** — run `npm run lint`, `npx playwright install chromium`, `npm test` and `npm run build`. Set `CHROMIUM_PATH` to use an existing Chromium executable.

## Hosting

For a static public demo, set the project root to `frontend`, build with `npm run build:demo`, and publish `dist/`. Demo and Benchmarks use bundled examples. Workflows requests live public data from GitHub when opened. No backend, worker or AI service is needed.

For a connected deployment use `npm run build`. The default API path is `/api/v1` on the same origin. To use a separate host, set `VITE_API_BASE_URL` at build time to the full API prefix, including `/api/v1`. Vite exposes these values in the browser. Keep provider credentials on the backend. Use a protected environment for real logs.

The connected views refresh each resource three seconds after its previous request settles. Requests time out after eight seconds. A partial outage shows **Degraded**, a complete outage shows **Disconnected**, and previously received data stays visible during recovery.

## Monitor public workflows

Open **Workflows** in the connected build. Paste a public GitHub repository URL or `owner/repo` and select a run to inspect its job steps. The browser reads the latest 20 runs and up to 100 jobs per attempt directly from GitHub. The monitor works independently of FastAPI and sends no credentials. Names entered here are sent to GitHub and held in the current view only.

The visible monitor refreshes every three minutes. Public API rate limits apply across tabs sharing an IP. Use manual refresh after a rate-limit error clears. Selecting a repository here does not register a webhook or import logs into **CI failures**.

## GitHub account mode

Use `npm run dev:github` with the configured backend. See [GitHub App setup](../docs/github-app.md) for permissions, callback settings and hosting.
