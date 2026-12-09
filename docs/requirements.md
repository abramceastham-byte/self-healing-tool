# Requirements (final version, December 8, 2026)

Status: **Done**, **Partly done**, or **Dropped**. "Evidence" points to code, tests, or screenshots.

## Functional requirements

| # | Requirement | Status | Evidence / notes |
|---|---|---|---|
| F1 | Connect a GitHub repo by adding one folder (`.selfheal/`) and one workflow file | **Done** | `install.sh`, `templates/`; the demo app was connected this way (`demo-app/.selfheal/`) |
| F2 | Support more than one language | **Done** | Python (pytest), Node (JS/TS, npm/pnpm/yarn), Java (Maven/Gradle). Tested on sample repos. `templates/tests/` |
| F3 | Catch production errors with Sentry | **Done** | `demo-app/app/main.py` `init_sentry()`; Sentry issues 7845382877 and 7845396397 (PRs #2, #3 in the demo repo) |
| F4 | Backend receives Sentry webhooks and checks the signature | **Done** | `backend/app/main.py`, `backend/tests/test_webhook.py` |
| F5 | Group duplicate errors so one bug doesn't start many fixes | **Done** | `backend/app/healer.py` (`DEDUPE_MINUTES`); `test_healer.py`. Kept in memory, so it resets when the backend restarts |
| F6 | Backend starts the fix workflow automatically | **Partly done** | Code and tests are done (`dispatch_workflow`, GitHub `workflow_dispatch`). Not yet run against the live GitHub API from a deployed backend; fixes so far were started by hand with the Sentry issue data |
| F7 | AI agent writes a failing test and a fix | **Done** | Gemini CLI in GitHub Actions; PRs #1–#4 in the demo repo each added a test and a fix. #4 fixed the harder time-zone bug |
| F8 | Choice of agent | **Done** | `agent: gemini` or `agent: claude-code` in `config.yml`. Codex (in the original plan) was **dropped** to stay on free tiers |
| F9 | Guard rails: block edits to protected files, reject a fix with no test | **Done** | `selfheal.py check`; `templates/tests/test_selfheal.py` |
| F10 | Run the repo's tests before opening a PR | **Done** | "Run tests" step in `self-heal.yml` |
| F11 | Open a PR with a plain-language summary | **Done** | `docs/screenshots/pr3-summary.png`, `docs/screenshots/pr4-summary.png` |
| F12 | Stop after N attempts per bug and ask for a human | **Done** | `max_attempts_per_bug` / `MAX_ATTEMPTS_PER_BUG`; `test_healer.py` |
| F13 | Approval mode vs auto-deploy mode | **Done** | `mode:` in `config.yml`; auto-deploy merges the PR, and the host deploys from the main branch |
| F14 | Deploy the fix | **Partly done** | Auto-deploy merges the PR. A host such as Railway would then deploy it, but the demo app is not hosted, so this has not been shown end to end |
| F15 | Roll back if errors rise after a deploy | **Dropped** (for this term) | Needs a hosted app plus error-rate data from Sentry; not started |
| F16 | Notify on Discord | **Done** | `discord_notify` (backend) and `selfheal.py notify` (workflow): fix started, PR ready, fix failed, gave up |
| F17 | Notify on Slack or email | **Dropped** | Discord only |
| F18 | Database of errors, attempts, deploys, and "fix memory" (Neon) | **Dropped** (for this term) | Attempts are kept in memory instead |
| F19 | Dashboard (React on Vercel) | **Dropped** (for this term) | Not started; GitHub PRs and Discord act as the interface |
| F20 | Demo app with a planted bug that the tests don't catch | **Done** | v1: `ZeroDivisionError` (fixed Dec 3). v2: a time-zone bug in "Trending this month" that only appears after a review is posted |

## Non-functional requirements

| # | Requirement | Status | Notes |
|---|---|---|---|
| N1 | Everything on free tiers | **Done** | Gemini free API key, GitHub Actions on public repos, Sentry free plan, Discord webhooks |
| N2 | No secrets in the repo | **Done** | Keys are GitHub secrets / environment variables; `.env.example` files only |
| N3 | Every AI change is reviewable (PR, not a direct push) in approval mode | **Done** | Default `mode: approval` |
| N4 | Automated tests for the tool itself | **Done** | backend 23, templates 21, demo app 22 (all passing Dec 8), plus a full run of the installed workflow on GitHub (run 48214438690) |
| N5 | Setup in about 15 minutes for a tester | **Partly done** | `TESTING.md`. Ubuntu/WSL needs an extra step (`python3-venv` or uv) |
