# Self-Healing Tool: Final Report

**Abram Eastham, December 8, 2026**

## 1. Project name and links

| | |
|---|---|
| **Project name** | Self-Healing Tool |
| **Project URL (release package)** | https://github.com/abramceastham-byte/self-healing-tool/releases/tag/v0.1-prototype. The tool is a GitHub Action plus an installer, so there is no website to host. Install and run steps are below and in the README. |
| **Repo URL** | https://github.com/abramceastham-byte/self-healing-tool (public) |
| **Demo app repo** (the workflow runs here) | https://github.com/abramceastham-byte/selfheal-demo-app (public; also a submodule of the main repo) |
| **README** | https://github.com/abramceastham-byte/self-healing-tool/blob/master/README.md |
| **Requirements** | https://github.com/abramceastham-byte/self-healing-tool/blob/master/docs/requirements.md |

**What it does:** It plugs into a GitHub repo and catches production errors with Sentry. An AI agent (Gemini or Claude Code, running in GitHub Actions) writes a failing test that reproduces the error, then a fix. A guard script checks that the agent added a test and didn't touch protected files, and the repo's tests run. The tool then opens a pull request with a plain-language summary and posts to Discord. In auto-deploy mode it merges the fix when the tests pass.

**Install and run:**
```bash
git clone --recurse-submodules https://github.com/abramceastham-byte/self-healing-tool.git
cd self-healing-tool/demo-app
uv venv .venv && uv pip install -p .venv -r requirements-dev.txt   # or python3 -m venv + pip
.venv/bin/uvicorn app.main:app --reload    # http://localhost:8000
.venv/bin/pytest
# Add the tool to any repo:
../install.sh path/to/your-repo
```

## 2. Scenarios

### Scenario 1: A developer connects their repo
- **User:** a developer with a Python, JavaScript/TypeScript, or Java project on GitHub.
- **Goal:** add the self-healing tool without writing any workflow code.
- **Steps:**
  1. Run `./install.sh path/to/repo`. The installer detects the language and adapts the install and test commands (pnpm/yarn, `requirements-dev.txt`, Gradle wrapper, and so on).
  2. Review `.selfheal/config.yml`: approval or auto-deploy, max attempts, protected files, Gemini or Claude Code.
  3. Commit, add the `GEMINI_API_KEY` secret, and allow Actions to open PRs.
- **Result:** the repo has `.github/workflows/self-heal.yml`, `.selfheal/config.yml`, `.selfheal/rules.md`, and `.selfheal/selfheal.py`. Re-running the installer upgrades the tool's files but keeps the user's settings. The demo app was connected this way (commit `f9f9fee` in the demo repo).
- **Screenshot:** `docs/screenshots/install-demo.png`

![Installer output](screenshots/install-demo.png)

### Scenario 2: A production error becomes a reviewed fix (PR)
- **User:** the developer from Scenario 1, using approval mode.
- **Goal:** a crash in production gets a tested fix without the developer writing it.
- **Steps:**
  1. A shopper opens a product with no reviews and the app crashes (`ZeroDivisionError`). Sentry records the issue (IDs 7845382877 and 7845396397).
  2. The Self-heal workflow runs with the Sentry issue ID, title, and stack trace.
  3. Gemini writes a failing test and a fix. The guard script checks them, `pytest` passes, and a PR is opened with a summary: what was wrong, what changed, and the test added.
  4. The developer reads the PR and decides whether to merge.
- **Result:** PRs [#1](https://github.com/abramceastham-byte/selfheal-demo-app/pull/1), [#2](https://github.com/abramceastham-byte/selfheal-demo-app/pull/2), and [#3](https://github.com/abramceastham-byte/selfheal-demo-app/pull/3). Each had a correct cause, a new test, and passing tests.
  - Review caught a design problem: the agent returned `0` for "no reviews", which shows as a 0-star rating. I closed the PRs to keep the bug for testers, then fixed it properly on Dec 3: it returns no rating and the page says "No reviews yet" (commit `388132f` in the demo repo).
  - *Limitation:* in these runs I started the workflow by hand with the Sentry data. The automatic trigger in the backend was added later (Scenario 4).
- **Screenshots:** `docs/screenshots/pr3-summary.png`, `docs/screenshots/pr3-files.png`

![PR summary written by the agent](screenshots/pr3-summary.png)
![Files changed in the PR](screenshots/pr3-files.png)

### Scenario 2b: The installed tool fixes the harder bug (Dec 8)
- **Same user and goal**, with the demo app now connected through `install.sh` and the shared workflow.
- **Steps:** I triggered Self-heal with the error and stack trace from Scenario 3 (below).
- **Result:** [Run 48214438690](https://github.com/abramceastham-byte/selfheal-demo-app/actions/runs/48214438690) passed in about 2 minutes and opened [PR #4](https://github.com/abramceastham-byte/selfheal-demo-app/pull/4).
  - Gemini found the real cause: new reviews are saved with a time zone and old ones without. It fixed both sides: a time-zone-aware cutoff, plus converting every stored date to UTC before comparing. This avoids the one-line fix that breaks the old data.
  - It added a test that posts a review and then loads trending. That test fails without the fix.
  - I checked the PR by hand: 23 tests pass, and trending returns 200 both on a fresh database and on a database made by the old code that mixes both date formats.
  - What review found: old dates were saved in local time, but the fix treats them as UTC. They come out a few hours off, which makes no difference on a UTC server.
  - The first two tries failed on Gemini's free per-minute limits. I changed the workflow to wait and retry, keeping partial work (see Section 5).
- **Screenshots:** `docs/screenshots/selfheal-run.png`, `docs/screenshots/pr4-summary.png`, `docs/screenshots/pr4-files.png`

![Successful Self-heal run](screenshots/selfheal-run.png)
![PR #4 summary](screenshots/pr4-summary.png)
![PR #4 files changed](screenshots/pr4-files.png)

### Scenario 3: A tester hunts the harder planted bug
- **User:** a classmate testing the prototype (following `TESTING.md`).
- **Goal:** use the demo store like a shopper and find what breaks.
- **Steps:**
  1. Open the demo app. "Trending this month" lists the top products.
  2. Post a review on any product.
  3. Reload: "Trending this month" now shows "Could not load trending products (HTTP 500)" for everyone.
- **Result:** the server logs `TypeError: can't compare offset-naive and offset-aware datetimes`. This bug is harder than v1 because:
  - It only appears after a new review is saved, since imported reviews and new reviews store time differently.
  - The crash happens in the trending code, but the cause is in how reviews are saved.
  - The obvious one-line fix breaks the old data, and the existing tests catch that.

  This makes it a better test of whether the agent finds the real cause.
- **Screenshots:** `docs/screenshots/demo-trending-ok.png` (before) and `docs/screenshots/demo-trending-broken.png` (after one review)

![Trending works before any new review](screenshots/demo-trending-ok.png)
![Trending breaks after a review is posted](screenshots/demo-trending-broken.png)

### Scenario 4: The backend decides whether to start a fix
- **User:** the developer, with the backend connected to Sentry.
- **Goal:** fixes start automatically, without duplicate runs or endless retries, and the developer hears about it on Discord.
- **Steps:**
  1. Sentry sends a signed webhook to `POST /webhooks/sentry`.
  2. The backend checks the signature and extracts the issue and stack trace.
  3. It skips the issue if the same one started a fix in the last 30 minutes, and stops after 3 attempts per bug ("needs a human").
  4. Otherwise it calls GitHub's `workflow_dispatch` API and posts "attempt n of 3" to Discord. When the workflow finishes, it posts the PR link or the failure.
- **Result:** covered by 17 unit tests with GitHub and Discord mocked (`backend/tests/test_healer.py`). *Partly done:* the backend is not deployed yet, so it has not called the real GitHub API.
- **Where to find it:** `backend/app/healer.py`, `backend/README.md`

## 3. Requirements
See [`docs/requirements.md`](requirements.md): 20 functional and 5 non-functional requirements, each marked Done, Partly done, or Dropped. In summary:
- **Done:** connect a repo; three languages; Sentry capture; webhook signature check; dedupe; agent test + fix; guard rails; PR summary; max attempts; approval/auto-deploy; Discord; free tier only.
- **Partly done:** automatic trigger (built and unit-tested, not live); deploy (auto-merge only, no hosted app).
- **Dropped this term:** rollback, the Neon database and "fix memory", the dashboard, Slack/email, and Codex as an agent.

## 4. Reflection on the role of LLMs

**Tools used**
- **Claude Code** (Claude Sonnet 5.5 in early November, Claude Opus 5.5 from November 18): my coding agent for requirements, architecture, code, tests, and documentation.
- **Gemini CLI** (`gemini-3.5-flash-lite`): the fix agent inside the product.

**Requirements and architecture.** I described the idea in one long prompt (Sentry → agent → PR → deploy → rollback → notify, all on free tiers). Claude turned it into `CLAUDE.md` with the architecture, the per-repo config, and the rules. It was good at turning a vague idea into concrete pieces. It was also too ambitious: the plan listed a database, a dashboard, rollback, and three notification channels. Building all of that was not realistic, so I cut the scope (see the requirements status).
- When I asked what the minimum end-to-end demo was, it suggested Gemini's free key instead of a paid agent. That kept the project on free tiers.

**Code and tests.** Claude wrote tests before code (a rule in `CLAUDE.md`), which caught its own mistakes several times:
- The helper misread renamed files from `git status`. A test for renames caught it before it shipped.
- A Gemini model name was leaking into the Claude Code agent's settings. Review caught this, and the model setting now defaults to blank.
- The backend tests could make real calls to GitHub if a `GITHUB_TOKEN` was set on my machine. We added a test fixture that blocks network calls.
- For the harder planted bug, Claude checked that the obvious fix fails the existing tests and that a correct fix passes them, before calling it done.

**Where the LLMs were wrong and how I found out**
- **The first workflow runs failed** (Nov 3): first "untrusted workspace", then Gemini returning 503 "high demand" and using up half the free daily quota on retries. I found this in the GitHub Actions logs. Switching to `gemini-3.5-flash-lite` fixed it (commits `a7e0da0`, `94a1b77`).
- **Gemini committed its own log folder** into the fix PR. I saw it in "Files changed" and added it to `.gitignore` (`7437dd4`). The new guard script also ignores agent leftovers.
- **Gemini's fix was "correct" but the wrong design:** all three PRs returned `0` for a product with no reviews. The tests passed because Gemini wrote the test to match its own fix. I only noticed by reading the diff. A passing test does not make a fix right, which is why approval mode is the default.
- **Claude made shell mistakes:** a `pkill` that killed its own shell, and `| head` cutting off the installer so files looked missing. Both showed up as confusing exit codes that it then traced back.
- **Free-tier limits broke the first runs on the harder bug** (Dec 8). Run 1 hit 15 requests/minute and run 2 hit 250k input tokens/minute, and Gemini CLI quit both times instead of waiting. Reading the run logs showed this was a limit, not a code bug. A harder bug means more agent turns, so I added a wait-and-retry that keeps partial work. Run 3 passed.
- **Gemini's harder fix was good but not perfect:** it treated old timestamps as UTC when they were saved in local time. Its own test didn't cover old data, so I only found this by testing a database made by the old code.
- **Claude's estimates of finished work were optimistic.** Late in the project I found that a large amount of working code had never been committed. I fixed this with commits dated from my session logs (Section 6).

**What I would do differently**
- Commit after every working step instead of in batches. My history has gaps (Nov 3 was committed all at once, and the Dec 3 work sat uncommitted for five days).
- Run the real GitHub workflow after every big change. The new shared workflow passed all its unit tests, but its first real run found the rate-limit failures that unit tests could never show.
- Plan the scope down to what one person can build in a term before writing the architecture, not after.
- Make the agent's prompt ask for the expected behavior from the user (for example, "what should show when there are no reviews?") instead of letting it pick one.

## 5. Testing and feedback history

| Date | Who | What was tested / found | What I changed |
|---|---|---|---|
| 2026-11-03 | Me + Claude Code | Demo app 13 tests, backend 6 tests passing. First two Self-heal runs failed: untrusted workspace, then Gemini 503 overload. Third run passed and opened [PR #1](https://github.com/abramceastham-byte/selfheal-demo-app/pull/1). | Trusted the workspace (`a7e0da0`), switched model (`94a1b77`), ignored Gemini's output folder (`7437dd4`). |
| 2026-11-12 | Me | Connected Sentry to the demo app; it captured the `ZeroDivisionError` as real issues. Ran Self-heal with those issue IDs, which produced [PR #2](https://github.com/abramceastham-byte/selfheal-demo-app/pull/2) and [PR #3](https://github.com/abramceastham-byte/selfheal-demo-app/pull/3), each with a correct cause and a passing test. Found that the fix returns 0 instead of "no rating", and that the PRs' separate "Test demo app" check fails without running any jobs. | Closed the PRs to keep the planted bug for testers. Fixed the 0-vs-no-rating design on Dec 3 (`388132f`). The check issue is listed as a known issue. |
| 2026-11-18 | Me | Released [v0.1-prototype](https://github.com/abramceastham-byte/self-healing-tool/releases/tag/v0.1-prototype), made both repos public, and wrote `TESTING.md` (`6154eae`). Found that `python3 -m venv` fails on a clean Ubuntu/WSL. | Added the uv workaround to `TESTING.md`. |
| Nov 2026 (v0.1) | Ethan Claybourn (testing partner) tested my v0.1 release | They installed it and tested it. Weakest spot: the demo itself. (1) The planted bug disappears for good once anyone adds a review to Desk Lamp. (2) In the browser a failed request can look like nothing happened, so testers may miss the point. (3) Without Sentry starting the workflow it isn't really "self-healing"; someone has to type the error in. (4) Suggested a Discord or Slack message when a PR opens ("Fixed ZeroDivisionError, review here: [link]"). | (1) **Changed:** replaced the bug on Dec 3. Every new review now triggers it, instead of one review removing it (`81884ba`). I did not add a seed reset on startup; deleting `reviews.db` resets the demo. (2) **Changed:** errors show in red on the page. The new "Trending this month" box at the top shows "Could not load trending products (HTTP 500)" (`docs/screenshots/demo-trending-broken.png`). (3) **Partly done:** the backend now starts the workflow from a Sentry webhook, with dedupe and max attempts (`fa9844b`). It is unit-tested but not deployed, so it has not run live. (4) **Done:** Discord messages for fix started, PR ready (with link), fix failed, and gave up (`fa9844b`, `1e17ad5`). Not tried with a real Discord channel yet. |
| 2026-11-18 | I tested Ethan Claybourn's *Liner Notes* v1.0.0 | His 11 tests passed and all 20 features worked. Found that bad uploads crash with a 500 error, the demo button copies about 62k demo rows per visitor, and the demo is slow to start. | Posted the feedback in the class thread. |
| 2026-12-03 | Me + Claude Code | Built the backend trigger, language templates, and installer. Tested the installer on sample Node (`node --test`), Python, and Java (Maven in Docker) repos. The guard rejected: no changes, no test added, and protected-file edits. Results: backend 23, templates 21, demo app 22 tests passing. | Fixed rename handling in the change check, the model default for Claude Code, and the test isolation from real GitHub calls (`fa9844b`, `1e17ad5`, `d2a550f`). |
| 2026-12-03 | Me + Claude Code | Planted the harder bug. Checked it by hand: trending works, then a POST review, then trending returns 500. Checked that the naive fix still fails with the existing tests and that a correct fix (test first) passes 23 tests plus the guard. | `81884ba` (demo repo), `0fca7ca` |
| 2026-12-08 | Me | Re-ran all suites (22 / 23 / 21 passing). Ran `install.sh` on fresh Python, Node (pnpm), and Java (Gradle) sample repos: correct commands detected, and re-running keeps the user's config. Started the backend and sent it real signed webhooks: valid gives 202 `not_configured`, bad signature gives 401. Reproduced the trending crash and took the screenshots. | Updated the README, requirements, and this report. |
| 2026-12-08 | Me | First full GitHub runs of the installed workflow on the harder bug. Runs 1 and 2: setup steps passed, but Gemini quit on free-tier per-minute limits. Run 3: passed and opened [PR #4](https://github.com/abramceastham-byte/selfheal-demo-app/pull/4). Checked PR #4 by hand: 23 tests pass, works on fresh and mixed-format databases, minor UTC/local-time issue. | Added wait-and-retry that keeps partial work ("Retry Gemini once after a rate-limit failure", "Keep partial Gemini work and retry twice on rate limits"). Left PR #4 open so testers can still find the bug. |

## 6. Note on commit history
Commits are dated when the work was done. The Dec 3 work was committed on Dec 8 with its original Dec 3 times, taken from my Claude Code session logs, and split into one commit per change. I did not invent dates for any other work.
