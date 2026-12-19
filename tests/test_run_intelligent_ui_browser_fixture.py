"""Browser-fixture CLI: flag-kombinationer afvises før noget startes."""
import importlib.util
from pathlib import Path

import pytest

_SRC = Path(__file__).resolve().parents[1] / "scripts/run_intelligent_ui_browser_fixture.py"


def _load():
    spec = importlib.util.spec_from_file_location("run_intelligent_ui_browser_fixture", _SRC)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_markdown_backticks_requires_markdown_example(monkeypatch):
    mod = _load()
    monkeypatch.setattr("sys.argv", ["fixture", "--markdown-backticks"])
    with pytest.raises(SystemExit) as exc:
        mod.main()
    assert exc.value.code == 2


def test_legacy_mcp_client_cannot_combine_with_ack(monkeypatch):
    mod = _load()
    monkeypatch.setattr("sys.argv", ["fixture", "--legacy-mcp-client", "--render-ack"])
    with pytest.raises(SystemExit) as exc:
        mod.main()
    assert exc.value.code == 2


def test_stats_a11y_cannot_combine_with_render_failure(monkeypatch):
    mod = _load()
    monkeypatch.setattr("sys.argv", ["fixture", "--stats-a11y", "--render-failure"])
    with pytest.raises(SystemExit) as exc:
        mod.main()
    assert exc.value.code == 2


def test_fixture_paths_live_under_the_repo():
    mod = _load()
    assert str(mod.FIXTURE).endswith("tests/fixtures/intelligent_ui_browser")
    assert "ms-playwright" in str(mod.BROWSER)
