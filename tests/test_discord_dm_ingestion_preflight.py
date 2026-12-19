"""Inventory one owner-stamped DM; the command never authorizes activation."""
import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load():
    spec = importlib.util.spec_from_file_location(
        "discord_dm_ingestion_preflight",
        ROOT / "scripts" / "discord_dm_ingestion_preflight.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _args(db, uploads):
    return ["preflight", "--database", str(db), "--uploads", str(uploads),
            "--owner", "owner-1", "--session", "sess-1"]


def test_it_prints_the_inventory_and_never_returns_zero(tmp_path, capsys, monkeypatch):
    mod = _load()
    seen = {}

    def _inspect(database, uploads, *, owner, session):
        seen.update(owner=owner, session=session)
        return {"dm": 4}

    monkeypatch.setattr(mod, "inspect", _inspect)
    monkeypatch.setattr(sys, "argv", _args(tmp_path / "db", tmp_path / "up"))
    assert mod.main() == 1
    assert json.loads(capsys.readouterr().out) == {"dm": 4}
    assert seen == {"owner": "owner-1", "session": "sess-1"}
