"""Decide what to do with a Sentry issue: start a fix, skip a duplicate, or give up.

State is kept in memory, so it resets when the service restarts. That is fine for the
prototype; the Neon database will hold it later.
"""
import os
import time
from dataclasses import dataclass

import httpx

MAX_DETAILS = 4000
MAX_FRAMES = 15


@dataclass
class Settings:
    github_token: str
    github_repo: str          # "owner/repo"
    github_ref: str           # branch the workflow runs on
    workflow_file: str
    discord_webhook_url: str
    max_attempts: int
    dedupe_minutes: int

    @property
    def configured(self) -> bool:
        return bool(self.github_token and self.github_repo)


def settings_from_env() -> Settings:
    return Settings(
        github_token=os.environ.get("GITHUB_TOKEN", ""),
        github_repo=os.environ.get("GITHUB_REPO", ""),
        github_ref=os.environ.get("GITHUB_REF", "main"),
        workflow_file=os.environ.get("GITHUB_WORKFLOW_FILE", "self-heal.yml"),
        discord_webhook_url=os.environ.get("DISCORD_WEBHOOK_URL", ""),
        max_attempts=int(os.environ.get("MAX_ATTEMPTS_PER_BUG", "3")),
        dedupe_minutes=int(os.environ.get("DEDUPE_MINUTES", "30")),
    )


def format_details(event: dict) -> str:
    """Turn a Sentry event into a short plain-text stack trace for the agent."""
    lines = []
    for exc in (event.get("exception") or {}).get("values") or []:
        lines.append(f"{exc.get('type', 'Error')}: {exc.get('value', '')}")
        frames = ((exc.get("stacktrace") or {}).get("frames") or [])[-MAX_FRAMES:]
        for f in frames:
            lines.append(f"  {f.get('filename', '?')}:{f.get('lineno', '?')} in {f.get('function', '?')}")
            if f.get("context_line"):
                lines.append(f"    {f['context_line'].strip()}")
    if event.get("culprit"):
        lines.append(f"Culprit: {event['culprit']}")
    request = event.get("request") or {}
    if request.get("url"):
        lines.append(f"Request: {request.get('method', '')} {request['url']}".replace("  ", " "))
    if not lines:
        lines.append(event.get("title") or "Unknown error")
    if event.get("web_url"):
        lines.append(f"Sentry: {event['web_url']}")
    return "\n".join(lines)[:MAX_DETAILS]


def dispatch_workflow(settings: Settings, inputs: dict, client: httpx.Client | None = None) -> None:
    """Start the repo's self-heal workflow (GitHub workflow_dispatch)."""
    url = (f"https://api.github.com/repos/{settings.github_repo}"
           f"/actions/workflows/{settings.workflow_file}/dispatches")
    headers = {
        "Authorization": f"Bearer {settings.github_token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    client = client or httpx.Client(timeout=10)
    res = client.post(url, headers=headers, json={"ref": settings.github_ref, "inputs": inputs})
    res.raise_for_status()


def discord_notify(settings: Settings, message: str, client: httpx.Client | None = None) -> None:
    if not settings.discord_webhook_url:
        return
    client = client or httpx.Client(timeout=10)
    client.post(settings.discord_webhook_url, json={"content": message[:2000]}).raise_for_status()


class Healer:
    def __init__(self, dispatch=dispatch_workflow, notify=discord_notify, clock=time.time):
        self.dispatch = dispatch
        self.notify = notify
        self.clock = clock
        self.attempts: dict[str, int] = {}
        self.last_started: dict[str, float] = {}
        self.gave_up: set[str] = set()

    def _notify(self, settings: Settings, message: str) -> None:
        try:
            self.notify(settings, message)
        except Exception:
            pass  # A failed notification must never block a fix.

    def handle(self, issue: dict, settings: Settings) -> dict:
        issue_id = issue["issue_id"]
        attempts = self.attempts.get(issue_id, 0)
        if not settings.configured:
            return {"action": "not_configured", "attempt": attempts}

        last = self.last_started.get(issue_id)
        if last is not None and self.clock() - last < settings.dedupe_minutes * 60:
            return {"action": "duplicate", "attempt": attempts}

        if attempts >= settings.max_attempts:
            if issue_id not in self.gave_up:
                self.gave_up.add(issue_id)
                self._notify(settings, f"Self-heal gave up on **{issue['title']}** after {attempts} "
                                       f"attempts. This bug needs a human.")
            return {"action": "max_attempts", "attempt": attempts}

        inputs = {
            "error_id": issue_id,
            "error_title": issue["title"][:200] or "Unknown error",
            "stack_trace": issue.get("details") or issue["title"],
        }
        try:
            self.dispatch(settings, inputs)
        except Exception as exc:
            self._notify(settings, f"Could not start a fix for **{issue['title']}**: {exc}")
            return {"action": "dispatch_failed", "attempt": attempts}

        attempts += 1
        self.attempts[issue_id] = attempts
        self.last_started[issue_id] = self.clock()
        self._notify(settings, f"New error in `{settings.github_repo}`: **{issue['title']}**. "
                               f"Starting a fix (attempt {attempts} of {settings.max_attempts}).")
        return {"action": "dispatched", "attempt": attempts}
