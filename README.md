# Self-Healing Tool

Plugs into a GitHub repo, catches production errors with Sentry, has an AI agent write a failing test and a fix, opens a PR with a plain-language summary, deploys it, rolls back if errors increase, and notifies you on Discord, Slack, or email.

Stack: FastAPI on Railway, Neon PostgreSQL, React on Vercel, Claude Code or Codex in GitHub Actions. All free tiers.

## Status
- [x] Project skeleton and `CLAUDE.md`
- [x] `demo-app/` with a planted bug (see `demo-app/README.md`)
- [x] Backend: Sentry webhook endpoint with signature check
- [x] Agent workflow (Gemini) in the demo app repo: writes a test and a fix, opens a PR
- [x] Drop-in `.selfheal/` folder for **Python, Node (JS/TS), and Java**, with `install.sh`
- [x] Gemini or Claude Code as the agent (one line in `config.yml`)
- [x] Backend: Sentry webhook starts the workflow, skips duplicates, stops after max attempts
- [x] Discord notifications (fix started, PR ready, fix failed, gave up)
- [x] `auto-deploy` mode merges a passing fix (your host deploys from the main branch)
- [ ] Rollback when errors rise, Neon database, dashboard, Slack and email

`demo-app/` is a git submodule (its own repo, so the workflow runs in it). Clone with `git clone --recurse-submodules`.

## Add it to your repo

```bash
git clone https://github.com/abramceastham-byte/self-healing-tool.git
./self-healing-tool/install.sh path/to/your-repo        # detects python, node, or java
./self-healing-tool/install.sh node path/to/your-repo   # or name the language
```

This adds:

| File | What it is |
|---|---|
| `.github/workflows/self-heal.yml` | The workflow: runs the agent, checks its changes, runs your tests, opens a PR |
| `.selfheal/config.yml` | Your settings: language, install and test commands, agent, approval vs auto-deploy, protected files |
| `.selfheal/rules.md` | Notes for the agent (starts with language-specific rules) |
| `.selfheal/selfheal.py` | Helper the workflow uses (no setup needed) |

The installer prints the remaining steps (add `GEMINI_API_KEY`, allow Actions to open PRs). Re-running it updates the workflow and helper but keeps your config and rules. The templates live in `templates/<language>/`.

**Testing this prototype?** Start with [`TESTING.md`](TESTING.md).

See `CLAUDE.md` for architecture, layout, and how to run each part.

## AI Use
This project documents AI tool use as required by the class.
- **Claude Code** (Anthropic) generated the project skeleton, `CLAUDE.md`, the demo app (`demo-app/`) with its tests and the planted bug documentation in `docs/planted-bugs.md`, the backend webhook endpoint with its tests, and the self-heal GitHub workflow.
- **Gemini** (Google, via Gemini CLI in GitHub Actions, model `gemini-3.5-flash-lite`) is the fix agent in the prototype. It wrote the fix and test in the demo app's first automated PR.
- The finished tool uses AI agents (Claude Code or Codex in GitHub Actions) to write tests and fixes for production errors. Those PRs will be labeled as AI-generated.
- All AI output is reviewed by me before use.
