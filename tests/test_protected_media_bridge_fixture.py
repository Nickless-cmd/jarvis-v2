"""Isoleret Android-fixture: token-gate og emulator-krav."""
import importlib.util
import json
from pathlib import Path

import pytest

_SRC = Path(__file__).resolve().parents[1] / "scripts/testing/protected_media_bridge_fixture.py"


def _load():
    spec = importlib.util.spec_from_file_location("protected_media_bridge_fixture", _SRC)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_rejects_the_shared_adb_server(monkeypatch):
    mod = _load()
    monkeypatch.setattr("sys.argv", ["fixture", "--adb-port", "5037", "--serial", "emulator-5554"])
    with pytest.raises(SystemExit):
        mod.main()


def test_rejects_a_physical_device_serial(monkeypatch):
    mod = _load()
    monkeypatch.setattr("sys.argv", ["fixture", "--adb-port", "5038", "--serial", "RFCX211W6CR"])
    with pytest.raises(SystemExit):
        mod.main()


class _Writer:
    def __init__(self):
        self.buf = b""

    def write(self, data):
        self.buf += data


def _handler(mod, path, auth):
    h = mod.FixtureServer.__new__(mod.FixtureServer)
    h.headers = {"Authorization": auth}
    h.path = path
    h.wfile = _Writer()
    h.send_response = lambda code: setattr(h, "status", code)
    h.send_header = lambda k, v: None
    h.end_headers = lambda: None
    return h


def test_whoami_accepts_the_fixture_bearer():
    mod = _load()
    h = _handler(mod, "/api/whoami", "Bearer fixture-token")
    h.do_GET()
    assert h.status == 200
    assert json.loads(h.wfile.buf)["canonical_user_id"] == "fixture-user"


def test_whoami_maps_second_account_bearer():
    mod = _load()
    h = _handler(mod, "/api/whoami", "Bearer fixture-token-b")
    h.do_GET()
    assert json.loads(h.wfile.buf)["user_id"] == "fixture-user-b"


def test_whoami_rejects_unknown_bearer_and_other_paths():
    mod = _load()
    h = _handler(mod, "/api/whoami", "Bearer wrong")
    h.do_GET()
    assert h.status == 404
    assert json.loads(h.wfile.buf) == {}
    h2 = _handler(mod, "/elsewhere", "Bearer fixture-token")
    h2.do_GET()
    assert h2.status == 404
