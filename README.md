# Self-Healing Tool

Plugs into a GitHub repo, catches production errors with Sentry, and has an AI agent write a failing test and a fix. It then opens a pull request with a plain-language summary and posts to Discord. In auto-deploy mode it merges the fix when the tests pass.

- **Final report:** [`docs/final-report.md`](docs/final-report.md)
- **Requirements and status:** [`docs/requirements.md`](docs/requirements.md)
- **Testing guide:** [`TESTING.md`](TESTING.md)
- **Release:** [v0.1-prototype](https://github.com/abramceastham-byte/self-healing-tool/releases/tag/v0.1-prototype)
- **Demo app repo** (where the workflow runs): https://github.com/abramceastham-byte/selfheal-demo-app

## How it works

```
your app ──error──▶ Sentry ──webhook──▶ backend (FastAPI)
                                          │ checks signature, skips duplicates,
                                          │ stops after N attempts
                                          ▼
                         GitHub Actions "Self-heal" workflow in your repo
                           1. AI agent (Gemini or Claude Code) writes a failing test + fix
                           2. guard: no protected-file edits, a test must be added
                           3. your test suite runs
                           4. opens a PR with a summary (auto-deploy: merges it)
                           5. posts the result to Discord
```

## Status (December 8, 2026)

**Works**
- `install.sh` adds the tool to a **Python, Node (JS/TS), or Java** repo.
- Self-heal workflow: the agent writes a test and a fix, the guard script checks them, the tests run, and a PR is opened. Real runs produced PRs #1–#3 (first bug) and [#4](https://github.com/abramceastham-byte/selfheal-demo-app/pull/4) (the harder time-zone bug, using the installed tool) in the demo repo.
- Gemini (free) or Claude Code as the agent: one line in `.selfheal/config.yml`.
- Backend: verifies Sentry webhooks, skips duplicates, limits attempts per bug, starts the workflow, and posts to Discord.
- Approval mode (a human merges) and auto-deploy mode (merges when tests pass).
- `demo-app/`: a product-reviews app with a planted time-zone bug.

**Does not work yet**
- Rollback when errors rise, the Neon database, the dashboard, and Slack/email notifications (see `docs/requirements.md`).
- The backend is not deployed, so Sentry → backend → workflow has only been tested with unit tests and mocked GitHub calls. The real fix runs so far were started by hand with the Sentry error details.

**Known issues**
- Gemini's free tier has per-minute limits (15 requests, 250k input tokens), and a hard bug can hit them. Gemini CLI then quits, so the workflow waits 65 seconds and retries up to twice, keeping the work done so far.
- GitHub doesn't start other workflows for PRs opened with the built-in Actions token, so the agent's PRs don't get the repo's separate "Test demo app" check. The tests do run and pass inside the Self-heal workflow before the PR is opened.
- PR #4's fix treats old timestamps (saved without a time zone) as UTC, but they were saved in the server's local time. On a server that runs in UTC (like Railway) this makes no difference.
- All three Gemini fixes returned `0` for a product with no reviews, which shows as a 0-star rating. The fix merged on Dec 3 returns "no rating" instead. PRs #1–#3 were closed so the planted bug stayed in place for testers. Agent fixes still need a human review.
- Attempt counts and dedupe are kept in memory and reset when the backend restarts.
- `docs/planted-bugs.md` (the answer key) still describes the first planted bug.

## Build and run

Requirements: Git, Python 3.11+ (3.12 recommended), and [uv](https://docs.astral.sh/uv/) (or `python3 -m venv` + pip).

```bash
git clone --recurse-submodules https://github.com/abramceastham-byte/self-healing-tool.git
cd self-healing-tool

# Demo app (http://localhost:8000)
cd demo-app && uv venv .venv && uv pip install -p .venv -r requirements-dev.txt
.venv/bin/uvicorn app.main:app --reload
.venv/bin/pytest                      # 22 tests

# Backend (http://localhost:8001); env vars are in backend/README.md
cd ../backend && uv venv .venv && uv pip install -p .venv -r requirements-dev.txt
.venv/bin/uvicorn app.main:app --reload --port 8001
.venv/bin/pytest                      # 23 tests

# Installer templates
cd .. && uv run --no-project --with pytest --with pyyaml pytest templates/tests   # 21 tests
```

`demo-app/` is a git submodule (its own repo, so the workflow runs in it).

## Add it to your repo

```bash
./self-healing-tool/install.sh path/to/your-repo        # detects python, node, or java
./self-healing-tool/install.sh node path/to/your-repo   # or name the language
```

| File | What it is |
|---|---|
| `.github/workflows/self-heal.yml` | The workflow: runs the agent, checks its changes, runs your tests, opens a PR |
| `.selfheal/config.yml` | Your settings: language, install/test commands, agent, approval vs auto-deploy, protected files |
| `.selfheal/rules.md` | Notes for the agent (starts with language-specific rules) |
| `.selfheal/selfheal.py` | Helper the workflow uses (no setup needed) |

Then add a `GEMINI_API_KEY` secret (free from https://aistudio.google.com/apikey) and allow Actions to open PRs. The installer prints these steps. Re-running it updates the workflow and helper but keeps your config and rules.

## Layout
- `backend/` FastAPI service: Sentry webhook, dedupe, workflow trigger, Discord
- `templates/` per-language files plus `common/` (workflow + `selfheal.py`); `install.sh` copies them into a repo
- `demo-app/` the test target (submodule)
- `docs/` final report, requirements, screenshots, answer key
- `.selfheal/` this repo's own example config (protected)

See `CLAUDE.md` for architecture and conventions.

## External code, services, and data

No code was copied from other projects. The app uses these libraries and services:

| What | Used for | Link |
|---|---|---|
| FastAPI, Uvicorn, Pydantic | Web framework for the backend and demo app | https://fastapi.tiangolo.com, https://www.uvicorn.org, https://docs.pydantic.dev |
| pytest, HTTPX | Tests and HTTP calls (GitHub API, Discord) | https://docs.pytest.org, https://www.python-httpx.org |
| PyYAML | Reading `.selfheal/config.yml` | https://pyyaml.org |
| SQLite | Demo app database | https://sqlite.org |
| Sentry + `sentry-sdk` | Catching errors; webhooks | https://docs.sentry.io/platforms/python/integrations/fastapi/ |
| GitHub Actions: `actions/checkout`, `setup-python`, `setup-node`, `setup-java` | Workflow steps | https://github.com/actions |
| `google-github-actions/run-gemini-cli` | Runs the Gemini agent | https://github.com/google-github-actions/run-gemini-cli |
| Gemini API (`gemini-3.5-flash-lite`, free tier) | Fix agent | https://ai.google.dev |
| Claude Code CLI (optional agent) | Fix agent | https://docs.claude.com/en/docs/claude-code |
| GitHub REST API (`workflow_dispatch`), `gh` CLI | Starting the workflow, opening PRs | https://docs.github.com/en/rest/actions/workflows |
| Discord webhooks | Notifications | https://discord.com/developers/docs/resources/webhook |
| uv | Python environments | https://docs.astral.sh/uv/ |

The demo app's products and reviews are made-up sample data.

## How LLMs were used
- **Claude Code** (Anthropic; Claude Sonnet 5.5 in November, Claude Opus 5.5 from November 18) was my coding agent. It wrote most of the code, tests, and docs under my direction: the skeleton and `CLAUDE.md`, the demo app and its planted bugs, the backend, the workflow, the language templates, `install.sh`, and drafts of the docs. Commits it helped write carry a `Co-Authored-By: Claude` line.
- **Gemini** (Google, `gemini-3.5-flash-lite` through Gemini CLI in GitHub Actions) is the tool's fix agent. It wrote the fixes and tests in demo-app PRs #1–#3.
- I reviewed the output, chose the scope and design, ran the tests, and tested the app by hand. Details and examples are in the LLM reflection in [`docs/final-report.md`](docs/final-report.md).
