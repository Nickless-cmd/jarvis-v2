"""Sandbox-navigation probe: unshare wrapper og Playwright-sti."""
import importlib.util
from pathlib import Path

_SRC = Path(__file__).resolve().parents[1] / "scripts/testing/probe_html_sandbox_navigation.py"


def _load():
    spec = importlib.util.spec_from_file_location("probe_html_sandbox_navigation", _SRC)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_main_wraps_probe_in_user_network_namespace(monkeypatch):
    mod = _load()
    seen = {}

    def fake_run(cmd, **kw):
        seen["cmd"] = cmd
        seen["cwd"] = kw.get("cwd")
        return type("R", (), {"returncode": 7})()

    monkeypatch.setattr(mod.subprocess, "run", fake_run)
    monkeypatch.setattr("sys.argv", ["probe"])
    assert mod.main() == 7
    assert seen["cmd"][0] == "unshare"
    assert "--user" in seen["cmd"] and "--net" in seen["cmd"]
    assert "--inside-network-namespace" in seen["cmd"]
    assert seen["cwd"] == mod.ROOT


def test_main_inside_namespace_runs_probe_directly(monkeypatch):
    mod = _load()
    monkeypatch.setattr(mod, "probe", lambda: 3)
    monkeypatch.setattr("sys.argv", ["probe", "--inside-network-namespace"])
    assert mod.main() == 3


def test_chrome_is_the_local_playwright_binary():
    mod = _load()
    assert "ms-playwright" in str(mod.CHROME)
    assert str(mod.CHROME).endswith("/chrome")
