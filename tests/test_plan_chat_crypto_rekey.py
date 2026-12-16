"""Read-only feasibility check for the limited SQLite chat rekey prototype."""
import importlib.util
import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load():
    spec = importlib.util.spec_from_file_location(
        "plan_chat_crypto_rekey", ROOT / "scripts" / "plan_chat_crypto_rekey.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _args(db, settings, users, paste):
    return ["plan", "--db", str(db), "--settings", str(settings), "--users", str(users),
            "--paste-dir", str(paste), "--backend", "headless"]


def test_missing_database_returns_two_without_disclosing_paths(tmp_path, capsys, monkeypatch):
    mod = _load()
    monkeypatch.setattr(sys, "argv", _args(tmp_path / "nope.db", tmp_path / "s",
                                             tmp_path / "u", tmp_path))
    assert mod.main() == 2
    err = capsys.readouterr().err
    assert "rekey plan unavailable" in err
    assert str(tmp_path) not in err


def test_a_valid_database_prints_the_plan(tmp_path, capsys, monkeypatch):
    mod = _load()
    db = tmp_path / "state.db"
    sqlite3.connect(str(db)).close()
    seen = {}

    def _plan(conn, **kwargs):
        seen.update(kwargs)
        return {"rows": 3}

    monkeypatch.setattr(mod, "plan_sqlite_rekey", _plan)
    monkeypatch.setattr(sys, "argv", _args(db, tmp_path / "s", tmp_path / "u", tmp_path))
    assert mod.main() == 0
    assert json.loads(capsys.readouterr().out) == {"rows": 3}
    assert seen["backend"] == "headless"


def test_a_symlinked_database_is_refused(tmp_path, capsys, monkeypatch):
    mod = _load()
    real = tmp_path / "real.db"
    sqlite3.connect(str(real)).close()
    link = tmp_path / "link.db"
    link.symlink_to(real)
    monkeypatch.setattr(sys, "argv", _args(link, tmp_path / "s", tmp_path / "u", tmp_path))
    assert mod.main() == 2
