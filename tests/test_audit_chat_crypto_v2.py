"""Read-only inventory of v2 ciphertext; never claims fleet rollback safety."""
import importlib.util
import json
import sqlite3
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load():
    spec = importlib.util.spec_from_file_location(
        "audit_chat_crypto_v2", ROOT / "scripts" / "audit_chat_crypto_v2.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _db(tmp_path):
    path = tmp_path / "state.db"
    conn = sqlite3.connect(str(path))
    conn.execute("CREATE TABLE chat_messages (content TEXT)")
    conn.execute("INSERT INTO chat_messages VALUES ('enc:v2:abc')")
    conn.execute("INSERT INTO chat_messages VALUES ('plain')")
    conn.commit()
    conn.close()
    return path


def test_inspect_database_counts_v2_ciphertext(tmp_path):
    mod = _load()
    counts = mod.inspect_database(_db(tmp_path))
    assert counts["chat_messages"] == 1
    assert counts["other"] == 0


def test_inspect_database_refuses_a_missing_file(tmp_path):
    mod = _load()
    with pytest.raises(ValueError, match="database unavailable"):
        mod.inspect_database(tmp_path / "nope.db")


def test_inspect_pastes_counts_files_with_the_marker(tmp_path):
    mod = _load()
    (tmp_path / "a.txt").write_bytes(b"plain text")
    (tmp_path / "b.txt").write_bytes(b"x enc:v2:yz")
    assert mod.inspect_pastes(tmp_path) == 1


def test_inspect_pastes_refuses_a_symlink(tmp_path):
    mod = _load()
    (tmp_path / "real.txt").write_bytes(b"enc:v2:x")
    (tmp_path / "link.txt").symlink_to(tmp_path / "real.txt")
    with pytest.raises(ValueError, match="symlink"):
        mod.inspect_pastes(tmp_path)


def test_main_reports_incomplete_on_a_bad_input(tmp_path, capsys, monkeypatch):
    mod = _load()
    monkeypatch.setattr(sys, "argv", ["audit", "--db", str(tmp_path / "nope.db"),
                                       "--paste-dir", str(tmp_path)])
    assert mod.main() == 2
    assert "audit incomplete" in capsys.readouterr().err


def test_main_never_claims_rollback_safety(tmp_path, capsys, monkeypatch):
    mod = _load()
    monkeypatch.setattr(sys, "argv", ["audit", "--db", str(_db(tmp_path)),
                                       "--paste-dir", str(tmp_path)])
    assert mod.main() == 0
    report = json.loads(capsys.readouterr().out)
    assert report["safe_to_rollback"] is False
    assert report["database_matches"] == 1
