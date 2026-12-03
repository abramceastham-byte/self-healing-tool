import json

import httpx
import pytest
from fastapi.testclient import TestClient

from app import healer as healer_mod
from app import main
from app.healer import Healer, Settings, discord_notify, dispatch_workflow, format_details

from .test_webhook import ALERT, SECRET, post

SETTINGS = Settings(
    github_token="gh-token",
    github_repo="me/app",
    github_ref="main",
    workflow_file="self-heal.yml",
    discord_webhook_url="https://discord.example/hook",
    max_attempts=2,
    dedupe_minutes=30,
)

EVENT_WITH_TRACE = {
    "issue_id": "777",
    "title": "ZeroDivisionError: division by zero",
    "culprit": "app.main in average_rating",
    "request": {"method": "GET", "url": "http://localhost/products/3/rating"},
    "exception": {
        "values": [
            {
                "type": "ZeroDivisionError",
                "value": "division by zero",
                "stacktrace": {
                    "frames": [
                        {"filename": "app/main.py", "lineno": 152, "function": "product_rating",
                         "context_line": "    avg = average_rating(ratings)"},
                        {"filename": "app/main.py", "lineno": 69, "function": "average_rating",
                         "context_line": "    return round(sum(ratings) / len(ratings), 2)"},
                    ]
                },
            }
        ]
    },
}


class Recorder:
    def __init__(self, fail=False):
        self.calls = []
        self.fail = fail

    def __call__(self, *args):
        self.calls.append(args)
        if self.fail:
            raise RuntimeError("boom")


class Clock:
    def __init__(self):
        self.now = 1_000_000.0

    def __call__(self):
        return self.now


@pytest.fixture
def parts():
    return Recorder(), Recorder(), Clock()


@pytest.fixture
def healer(parts):
    dispatch, notify, clock = parts
    return Healer(dispatch=dispatch, notify=notify, clock=clock)


ISSUE = {"issue_id": "777", "title": "ZeroDivisionError: division by zero", "details": "trace"}


# --- format_details ---------------------------------------------------------

def test_format_details_includes_exception_frames_and_request():
    text = format_details(EVENT_WITH_TRACE)
    assert "ZeroDivisionError: division by zero" in text
    assert "app/main.py:69 in average_rating" in text
    assert "return round(sum(ratings) / len(ratings), 2)" in text
    assert "GET http://localhost/products/3/rating" in text


def test_format_details_is_truncated():
    event = {"exception": {"values": [{"type": "E", "value": "x" * 10_000}]}}
    assert len(format_details(event)) <= 4000


def test_format_details_falls_back_to_link():
    text = format_details({"title": "Boom", "web_url": "https://sentry.io/i/1"})
    assert "https://sentry.io/i/1" in text


# --- Healer decisions -------------------------------------------------------

def test_first_report_dispatches_and_notifies(healer, parts):
    dispatch, notify, _ = parts
    result = healer.handle(ISSUE, SETTINGS)
    assert result == {"action": "dispatched", "attempt": 1}
    assert dispatch.calls == [(SETTINGS, {"error_id": "777",
                                          "error_title": "ZeroDivisionError: division by zero",
                                          "stack_trace": "trace"})]
    assert len(notify.calls) == 1
    assert "attempt 1 of 2" in notify.calls[0][1]


def test_repeat_within_cooldown_is_duplicate(healer, parts):
    dispatch, _, clock = parts
    healer.handle(ISSUE, SETTINGS)
    clock.now += 60
    assert healer.handle(ISSUE, SETTINGS) == {"action": "duplicate", "attempt": 1}
    assert len(dispatch.calls) == 1


def test_repeat_after_cooldown_is_new_attempt(healer, parts):
    dispatch, _, clock = parts
    healer.handle(ISSUE, SETTINGS)
    clock.now += 31 * 60
    assert healer.handle(ISSUE, SETTINGS) == {"action": "dispatched", "attempt": 2}
    assert len(dispatch.calls) == 2


def test_stops_after_max_attempts_and_notifies_once(healer, parts):
    dispatch, notify, clock = parts
    for _ in range(2):
        healer.handle(ISSUE, SETTINGS)
        clock.now += 31 * 60
    notify.calls.clear()
    assert healer.handle(ISSUE, SETTINGS) == {"action": "max_attempts", "attempt": 2}
    clock.now += 31 * 60
    assert healer.handle(ISSUE, SETTINGS) == {"action": "max_attempts", "attempt": 2}
    assert len(dispatch.calls) == 2
    assert len(notify.calls) == 1
    assert "needs a human" in notify.calls[0][1]


def test_different_issues_are_tracked_separately(healer, parts):
    dispatch, _, _ = parts
    healer.handle(ISSUE, SETTINGS)
    other = {**ISSUE, "issue_id": "888"}
    assert healer.handle(other, SETTINGS)["action"] == "dispatched"
    assert len(dispatch.calls) == 2


def test_not_configured_does_nothing(healer, parts):
    dispatch, notify, _ = parts
    bare = Settings(github_token="", github_repo="", github_ref="main", workflow_file="self-heal.yml",
                    discord_webhook_url="", max_attempts=3, dedupe_minutes=30)
    assert healer.handle(ISSUE, bare) == {"action": "not_configured", "attempt": 0}
    assert dispatch.calls == [] and notify.calls == []


def test_dispatch_failure_is_reported_and_not_counted(parts):
    _, notify, clock = parts
    failing = Healer(dispatch=Recorder(fail=True), notify=notify, clock=clock)
    assert failing.handle(ISSUE, SETTINGS) == {"action": "dispatch_failed", "attempt": 0}
    assert "Could not start" in notify.calls[-1][1]
    # The failure did not use up an attempt or start a cooldown.
    failing.dispatch = Recorder()
    assert failing.handle(ISSUE, SETTINGS) == {"action": "dispatched", "attempt": 1}


def test_notify_failure_does_not_break_dispatch(parts):
    dispatch, _, clock = parts
    h = Healer(dispatch=dispatch, notify=Recorder(fail=True), clock=clock)
    assert h.handle(ISSUE, SETTINGS)["action"] == "dispatched"


# --- HTTP calls -------------------------------------------------------------

def test_dispatch_workflow_calls_github_api():
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        seen["auth"] = request.headers["Authorization"]
        seen["body"] = json.loads(request.content)
        return httpx.Response(204)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    dispatch_workflow(SETTINGS, {"error_id": "1"}, client=client)
    assert seen["url"] == "https://api.github.com/repos/me/app/actions/workflows/self-heal.yml/dispatches"
    assert seen["auth"] == "Bearer gh-token"
    assert seen["body"] == {"ref": "main", "inputs": {"error_id": "1"}}


def test_dispatch_workflow_raises_on_error():
    client = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(404)))
    with pytest.raises(httpx.HTTPStatusError):
        dispatch_workflow(SETTINGS, {}, client=client)


def test_discord_notify_posts_content_and_skips_without_url():
    seen = []
    client = httpx.Client(transport=httpx.MockTransport(
        lambda r: seen.append(json.loads(r.content)) or httpx.Response(204)))
    discord_notify(SETTINGS, "hello", client=client)
    assert seen == [{"content": "hello"}]
    no_url = Settings(**{**SETTINGS.__dict__, "discord_webhook_url": ""})
    discord_notify(no_url, "hello", client=client)
    assert len(seen) == 1


def test_settings_from_env(monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "t")
    monkeypatch.setenv("GITHUB_REPO", "o/r")
    monkeypatch.setenv("MAX_ATTEMPTS_PER_BUG", "5")
    monkeypatch.delenv("GITHUB_REF", raising=False)
    s = healer_mod.settings_from_env()
    assert (s.github_token, s.github_repo, s.github_ref, s.max_attempts) == ("t", "o/r", "main", 5)


# --- Webhook wiring ---------------------------------------------------------

def test_webhook_hands_issue_with_details_to_healer(monkeypatch):
    monkeypatch.setenv("SENTRY_WEBHOOK_SECRET", SECRET)
    monkeypatch.setenv("GITHUB_TOKEN", "t")
    monkeypatch.setenv("GITHUB_REPO", "o/r")
    dispatch = Recorder()
    monkeypatch.setattr(main, "HEALER", Healer(dispatch=dispatch, notify=Recorder()))
    res = post(TestClient(main.app), {"action": "triggered", "data": {"event": EVENT_WITH_TRACE}})
    assert res.status_code == 202
    assert res.json()["action"] == "dispatched"
    inputs = dispatch.calls[0][1]
    assert inputs["error_id"] == "777"
    assert "average_rating" in inputs["stack_trace"]


def test_webhook_without_github_config_still_accepts(monkeypatch):
    monkeypatch.setenv("SENTRY_WEBHOOK_SECRET", SECRET)
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    monkeypatch.delenv("GITHUB_REPO", raising=False)
    monkeypatch.setattr(main, "HEALER", Healer(dispatch=Recorder(), notify=Recorder()))
    res = post(TestClient(main.app), ALERT)
    assert res.status_code == 202
    assert res.json()["action"] == "not_configured"
