import pytest

from app import main
from app.healer import Healer


@pytest.fixture(autouse=True)
def no_real_calls(monkeypatch):
    """Tests must never hit GitHub or Discord, even if those env vars are set locally."""
    for var in ("GITHUB_TOKEN", "GITHUB_REPO", "DISCORD_WEBHOOK_URL"):
        monkeypatch.delenv(var, raising=False)

    def refuse(*args, **kwargs):
        raise AssertionError("test tried to make a real network call")

    monkeypatch.setattr(main, "HEALER", Healer(dispatch=refuse, notify=refuse))
