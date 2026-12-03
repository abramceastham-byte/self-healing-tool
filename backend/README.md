# Backend

FastAPI service for the self-healing tool (Railway).

```bash
uv venv --clear .venv && uv pip install -p .venv -r requirements-dev.txt
.venv/bin/pytest
.venv/bin/uvicorn app.main:app --reload --port 8001
```

## What it does
`POST /webhooks/sentry`:
1. Checks Sentry's `Sentry-Hook-Signature`.
2. Pulls out the issue ID, title, and a short stack trace.
3. Decides what to do (`app/healer.py`):
   - **dispatched**: starts the repo's Self-heal workflow and posts to Discord.
   - **duplicate**: the same issue already started a fix in the last `DEDUPE_MINUTES`.
   - **max_attempts**: the bug already had `MAX_ATTEMPTS_PER_BUG` tries; posts "needs a human" once.
   - **not_configured**: `GITHUB_TOKEN` or `GITHUB_REPO` is missing, so it does nothing.
   - **dispatch_failed**: GitHub refused; posts the error to Discord and doesn't count the attempt.

The workflow itself posts to Discord when the PR is ready (or the fix failed).

Attempt counts are kept in memory, so they reset when the service restarts. The Neon database will hold them later.

## Environment variables

| Variable | Needed | What it is |
|---|---|---|
| `SENTRY_WEBHOOK_SECRET` | yes | Client secret of your Sentry internal integration |
| `GITHUB_TOKEN` | yes | Fine-grained token with **Actions: Read and write** on the connected repo |
| `GITHUB_REPO` | yes | The connected repo, e.g. `abramceastham-byte/selfheal-demo-app` |
| `GITHUB_REF` | no | Branch the workflow runs on (default `main`) |
| `GITHUB_WORKFLOW_FILE` | no | Default `self-heal.yml` |
| `DISCORD_WEBHOOK_URL` | no | Discord channel webhook; leave unset to turn off notifications |
| `MAX_ATTEMPTS_PER_BUG` | no | Default `3` |
| `DEDUPE_MINUTES` | no | Ignore repeat reports of the same issue for this long (default `30`) |

## Connect Sentry
1. Deploy the backend (or run it locally behind a tunnel such as `cloudflared tunnel --url http://localhost:8001`).
2. In Sentry: **Settings > Developer Settings > Custom Integrations > New Internal Integration**.
   Set the webhook URL to `https://<backend>/webhooks/sentry`, turn on **Alert Rule Action**, and give it Issue & Event **Read** access. Copy the client secret into `SENTRY_WEBHOOK_SECRET`.
3. Add an alert rule ("a new issue is created" → send a notification via your integration).
