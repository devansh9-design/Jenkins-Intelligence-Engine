# Connect GitHub Actions

The Repositories tab lists repositories that both the signed-in user and the GitHub App can access. Choose one to see its latest 20 runs, then open a run for jobs and steps (up to 100 jobs). The dashboard remembers the selection per GitHub account. **Forget selection** clears the preference. **Sign out** ends the browser session. Manage installation permissions on GitHub.

This mode reads workflow metadata and selected failed public job logs. It keeps the shared failure database, webhook handlers and simulator offline. The public Workflows tab still makes anonymous requests directly to GitHub. The hosted Demo tab uses sample data.

## Local setup

1. Register a [GitHub App](https://github.com/settings/apps/new) with homepage `http://localhost:5173` and callback URL `http://localhost:5173/api/v1/account/callback`. Grant read-only Actions and Metadata repository permissions. Disable webhooks for this dashboard.
2. Install the Python dependencies in `backend/requirements.txt`. In `backend/.env`, set `DASHBOARD_MODE=github`, `DASHBOARD_ORIGIN=http://localhost:5173`, the app URL slug in `GITHUB_APP_SLUG`, and the app's `GITHUB_CLIENT_ID` and `GITHUB_CLIENT_SECRET`. Generate a stable `DASHBOARD_KEY` using the command below. Keep the key and client secret on the backend only.

```bash
python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())'
```

3. From `backend/`, start `uvicorn main:app --no-access-log`. In a second terminal from `frontend/`, run `npm ci` and `npm run dev:github`.
4. Open [the dashboard](http://localhost:5173), sign in, install the app on a selected public repository with Actions runs, then refresh the repository list. Verify that reloading restores the selection and signing out removes the workflow view.

## Hosting

Build with `npm run build:github`. Serve `frontend/dist` over HTTPS and proxy `/api/v1/account/` to FastAPI on the same origin. Update the registered callback URL and dashboard origin together. Omit the trailing slash from the origin. Exclude callback query strings from request logs.

Use persistent database storage and keep the encryption key consistent across instances. Sessions expire after eight hours or at GitHub token expiry, whichever comes first. Sign in again to renew. Automated tests simulate GitHub responses. Verify the real authorization callback with the registered app before launch.


## Storage and analysis

Set `DATABASE_URL` on the backend to a dedicated PostgreSQL connection URL. The app accepts `postgresql://` and `postgres://` and uses async Psycopg 3. For a remote database use TLS, for example `?sslmode=require`. Neon direct URLs can retain `channel_binding=require`. Switching databases creates empty tables on startup. Existing SQLite sessions and choices are not migrated. Sign in again after switching.

SQLite on ephemeral hosting can reset. The browser remembers a public repository ID per GitHub account and can restore it after sign-in when GitHub still grants access. Forget selection clears the browser copy on this device and the server preference. Other browsers may retain their own copy.

With the Repositories tab visible, the dashboard polls the latest 20 runs every three minutes. Choosing a specific run keeps it selected. There is no background worker in this mode. The server reads up to 5 MB of a failed public job log, keeps the final 256 KB for parsing and shows up to three redacted evidence lines. Redaction is best effort. A partial download is rejected. Exact rules take priority over token similarity. The benchmark in the README covers the original rules and Ollama, not the similarity fallback.

Set `GROQ_API_KEY` only on the server to enable the optional AI button. The default Groq model is `openai/gpt-oss-20b`. Override it with `GROQ_MODEL` if required. Review the displayed lines before sending them. Without a key the dashboard still provides local suggestions. Never include provider keys in the frontend build, commits or screenshots.
