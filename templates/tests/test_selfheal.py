"""Tests for templates/common/.selfheal/selfheal.py.

Run from the repo root:
  uv run --with pytest --with pyyaml pytest templates/tests
"""
import importlib.util
import json
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "common" / ".selfheal" / "selfheal.py"

spec = importlib.util.spec_from_file_location("selfheal", SCRIPT)
selfheal = importlib.util.module_from_spec(spec)
spec.loader.exec_module(selfheal)


def load_template(lang):
    return selfheal.load_config(ROOT / lang / ".selfheal" / "config.yml")


# --- config -----------------------------------------------------------------

@pytest.mark.parametrize("lang,test_cmd", [("python", "pytest"), ("node", "npm test"), ("java", "mvn -B test")])
def test_each_template_config_loads(lang, test_cmd):
    cfg = load_template(lang)
    assert cfg["language"] == lang
    assert cfg["test_command"] == test_cmd
    assert cfg["agent"] == "gemini"
    assert cfg["agent_model"] == "gemini-3.5-flash-lite"
    assert ".github/workflows/**" in cfg["protected_files"]


def test_defaults_fill_missing_keys():
    cfg = selfheal.with_defaults({"language": "node", "agent": "claude-code"})
    assert cfg["test_command"] == "npm test"
    assert cfg["install_command"] == "npm ci"
    assert cfg["agent_model"] == "claude-opus-5-5"
    assert cfg["mode"] == "approval"
    assert "*.test.*" in cfg["test_paths"]


def test_unknown_language_or_agent_is_rejected():
    with pytest.raises(ValueError, match="language"):
        selfheal.with_defaults({"language": "cobol"})
    with pytest.raises(ValueError, match="agent"):
        selfheal.with_defaults({"language": "python", "agent": "skynet"})


def test_github_output_lines_are_single_line():
    lines = selfheal.github_outputs(selfheal.with_defaults({"language": "java"}))
    assert "language=java" in lines
    assert "test_command=mvn -B test" in lines
    assert all("\n" not in line for line in lines)


# --- prompt -----------------------------------------------------------------

def test_prompt_contains_error_rules_and_test_command():
    cfg = selfheal.with_defaults({"language": "python", "protected_files": [".env*"]})
    text = selfheal.build_prompt(cfg, "ZeroDivisionError", "app/main.py:69", "- Be careful.")
    assert "ZeroDivisionError" in text and "app/main.py:69" in text
    assert "- Be careful." in text
    assert "`pytest`" in text
    assert "- .env*" in text


# --- check ------------------------------------------------------------------

PY = selfheal.with_defaults({"language": "python", "protected_files": [".github/workflows/*", ".selfheal/*"]})
NODE = selfheal.with_defaults({"language": "node", "protected_files": [".selfheal/*"]})
JAVA = selfheal.with_defaults({"language": "java", "protected_files": [".selfheal/*"]})


def test_good_python_change_passes():
    assert selfheal.check(["app/main.py", "tests/test_rating.py"], PY) == []


def test_no_changes_fails():
    assert selfheal.check([], PY) == ["agent made no changes"]


def test_protected_file_fails():
    problems = selfheal.check([".github/workflows/self-heal.yml", "tests/test_x.py"], PY)
    assert problems == ["protected file changed: .github/workflows/self-heal.yml"]


def test_fix_without_test_fails():
    assert selfheal.check(["app/main.py"], PY) == ["no test file added or changed"]


@pytest.mark.parametrize("path", ["src/rating.test.js", "src/rating.spec.ts", "src/__tests__/rating.js",
                                  "test/rating.js"])
def test_node_test_locations(path):
    assert selfheal.check(["src/rating.js", path], NODE) == []


def test_java_test_location():
    assert selfheal.check(["src/main/java/A.java", "src/test/java/ATest.java"], JAVA) == []
    assert selfheal.check(["src/main/java/A.java"], JAVA) == ["no test file added or changed"]


def test_agent_artifacts_are_ignored():
    files = ["tests/test_x.py", "app/x.py", ".gemini/settings.json", "gemini-artifacts/log.txt",
             "gha-creds-abc.json"]
    assert selfheal.changed_code(files) == ["tests/test_x.py", "app/x.py"]


def test_git_status_parsing(tmp_path):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    (tmp_path / "a.py").write_text("x")
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "b with space.py").write_text("y")
    assert sorted(selfheal.git_changed_files(tmp_path)) == ["a.py", "sub/b with space.py"]


# --- notify -----------------------------------------------------------------

def test_notify_messages():
    ok = selfheal.notify_message("success", "Boom", "https://gh/pr/1", "https://gh/run/1", "approval")
    assert "ready for review" in ok and "https://gh/pr/1" in ok
    merged = selfheal.notify_message("success", "Boom", "https://gh/pr/1", "https://gh/run/1", "auto-deploy")
    assert "merged" in merged
    bad = selfheal.notify_message("failure", "Boom", "", "https://gh/run/1", "approval")
    assert "could not fix" in bad and "https://gh/run/1" in bad


def test_notify_skips_without_webhook(monkeypatch):
    sent = []
    monkeypatch.setattr(selfheal, "post_json", lambda url, body: sent.append((url, body)))
    selfheal.send_discord("", "hi")
    assert sent == []
    selfheal.send_discord("https://discord.example/hook", "hi")
    assert sent == [("https://discord.example/hook", {"content": "hi"})]


def test_workflow_and_templates_are_valid_yaml():
    import yaml
    wf = yaml.safe_load((ROOT / "common" / ".github" / "workflows" / "self-heal.yml").read_text())
    assert set(wf[True]["workflow_dispatch"]["inputs"]) == {"error_id", "error_title", "stack_trace"}
    for lang in ("python", "node", "java"):
        assert (ROOT / lang / ".selfheal" / "rules.md").read_text().strip()
    json.dumps(wf)  # serialisable, i.e. no odd YAML types
