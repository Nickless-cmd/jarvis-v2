"""config.py er env-styret: sat variabel vinder, ellers produktionsdefaulten."""
from __future__ import annotations

import importlib
from pathlib import Path

import pytest


@pytest.fixture()
def _genindlaes_config(monkeypatch):
    """Genindlæs config under testens env og gendan bagefter."""
    import os

    import core.runtime.config as config

    _prev_home = os.environ.get("HOME")

    def _genindlaes():
        importlib.reload(config)
        return config

    yield _genindlaes
    if _prev_home is not None:
        os.environ["HOME"] = _prev_home
    else:
        os.environ.pop("HOME", None)
    for navn in ("JARVIS_HOME", "JARVIS_STATE_DIR", "JARVIS_DB_PATH"):
        os.environ.pop(navn, None)
    importlib.reload(config)


def test_default_er_produktionsstien(monkeypatch, tmp_path, _genindlaes_config):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("JARVIS_HOME", raising=False)
    monkeypatch.delenv("JARVIS_STATE_DIR", raising=False)
    cfg = _genindlaes_config()
    assert cfg.JARVIS_HOME == tmp_path / ".jarvis-v2"
    assert cfg.STATE_DIR == tmp_path / ".jarvis-v2" / "state"


def test_jarvis_home_env_vinder(monkeypatch, tmp_path, _genindlaes_config):
    monkeypatch.setenv("JARVIS_HOME", str(tmp_path / "hjem"))
    monkeypatch.delenv("JARVIS_STATE_DIR", raising=False)
    cfg = _genindlaes_config()
    assert cfg.JARVIS_HOME == tmp_path / "hjem"
    assert cfg.STATE_DIR == tmp_path / "hjem" / "state"


def test_jarvis_state_dir_env_vinder(monkeypatch, tmp_path, _genindlaes_config):
    monkeypatch.setenv("JARVIS_HOME", str(tmp_path / "hjem"))
    monkeypatch.setenv("JARVIS_STATE_DIR", str(tmp_path / "state-uden-for"))
    cfg = _genindlaes_config()
    assert cfg.STATE_DIR == tmp_path / "state-uden-for"


def test_afledte_stier_foelger_home(monkeypatch, tmp_path, _genindlaes_config):
    monkeypatch.setenv("JARVIS_HOME", str(tmp_path / "h"))
    cfg = _genindlaes_config()
    assert cfg.CONFIG_DIR == tmp_path / "h" / "config"
    assert cfg.LOG_DIR == tmp_path / "h" / "logs"
    assert cfg.SESSIONS_DIR == tmp_path / "h" / "sessions"
    assert cfg.SETTINGS_FILE == tmp_path / "h" / "config" / "runtime.json"


def test_tilde_i_env_udvides(monkeypatch, tmp_path, _genindlaes_config):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("JARVIS_HOME", "~/flyttet")
    cfg = _genindlaes_config()
    assert cfg.JARVIS_HOME == Path(tmp_path) / "flyttet"


def test_jarvis_db_path_vinder_over_state_dir_og_home(monkeypatch, tmp_path, _genindlaes_config):
    monkeypatch.setenv("JARVIS_HOME", str(tmp_path / "hjem"))
    monkeypatch.setenv("JARVIS_STATE_DIR", str(tmp_path / "state"))
    monkeypatch.setenv("JARVIS_DB_PATH", str(tmp_path / "egen" / "wt.db"))
    cfg = _genindlaes_config()
    assert cfg.DB_PATH == tmp_path / "egen" / "wt.db"


def test_jarvis_db_path_default_foelger_state_dir(monkeypatch, tmp_path, _genindlaes_config):
    monkeypatch.setenv("JARVIS_STATE_DIR", str(tmp_path / "state"))
    monkeypatch.delenv("JARVIS_DB_PATH", raising=False)
    cfg = _genindlaes_config()
    assert cfg.DB_PATH == tmp_path / "state" / "jarvis.db"


def test_jarvis_db_path_tom_eller_blank_falder_tilbage(monkeypatch, tmp_path, _genindlaes_config):
    monkeypatch.setenv("JARVIS_STATE_DIR", str(tmp_path / "state"))
    monkeypatch.setenv("JARVIS_DB_PATH", "   ")
    cfg = _genindlaes_config()
    assert cfg.DB_PATH == tmp_path / "state" / "jarvis.db"
