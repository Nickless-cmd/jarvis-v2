"""Kortlivede læsninger og uafhængige commits i chat- og kodekontekst."""
import sqlite3

import pytest

from core.runtime import db_core
from core.services import contextual_resolution as cr
from core.services import contextual_resolution_chat as chat
from core.services import contextual_resolution_code as code
from core.services import contextual_resolution_continuity as kont
from core.services import cross_session_threads as threads


@pytest.fixture
def prompt(tmp_path, monkeypatch):
    path = tmp_path / "prompt.db"
    db = sqlite3.connect(path, isolation_level=None)
    kont.ensure_tables(db)
    db.execute("CREATE TABLE chat_sessions (session_id TEXT PRIMARY KEY)")
    db.execute("INSERT INTO chat_sessions VALUES ('s')")
    monkeypatch.setattr(db_core, "DB_PATH", path)
    monkeypatch.setattr(cr, "get_runtime_state_value", lambda *a: True)
    monkeypatch.setattr(cr, "_aktuelt_besked_id", lambda sid: "m")
    monkeypatch.setattr(kont, "current_binding", lambda: ("owner", "ws"))
    monkeypatch.setattr("core.services.run_autonomy_context.current_run_id", lambda: "")
    monkeypatch.setattr("core.services.scoped_recall_policy.require_private_scope", lambda sid: "owner")
    monkeypatch.setattr("core.services.conversation_history.get_context_turns", lambda *a, **kw: [])
    monkeypatch.setattr(cr, "_open_loop_candidates", lambda *a: [])
    monkeypatch.setattr(cr, "_recall_candidates", lambda *a: [])
    monkeypatch.setattr(code, "_in_code_scope", lambda: True)
    monkeypatch.setattr(threads, "_load", lambda: [
        {"thread_id": "thr-1", "topic": "drivhuset", "status": "active"},
    ])
    try:
        yield db
    finally:
        db.close()


def test_en_laesning_pr_statuspar_med_samme_orden_og_frisk_kilde(prompt, monkeypatch):
    loads = []

    def source():
        loads.append(1)
        return [{"thread_id": f"{len(loads)}-{n}", "status": status, "topic": "drivhuset"}
                for n, status in enumerate(("paused", "active", "closed", "active"))]

    monkeypatch.setattr(threads, "_load", source)
    for n in (1, 2):
        found = cr._thread_candidates("drivhuset", cr._now_utc())
        assert [c.ref for c in found] == [f"{n}-1", f"{n}-3", f"{n}-0"]
    assert len(loads) == 2
    cr._milestone_candidates("drivhuset", "s")
    assert len(loads) == 3


def test_kun_en_privat_forbindelse_pr_chat_og_begge_rapporteringer(prompt, monkeypatch):
    opened = []
    connect = sqlite3.connect

    def counted(path, *args, **kwargs):
        db = connect(path, *args, **kwargs)
        if str(path) == str(db_core.DB_PATH):
            opened.append(db)
        return db

    monkeypatch.setattr(sqlite3, "connect", counted)
    for n in (1, 2):
        assert "drivhuset" in chat.build_chat_mode_contract_section("drivhuset", session_id="s")
        row = prompt.execute("SELECT delivery, selected_json, injected_json "
                             "FROM contextual_resolution_turns").fetchone()
        assert row[0] == "injected" and all("thr-1" in value for value in row[1:])
        assert len(opened) == n
        with pytest.raises(sqlite3.ProgrammingError):
            opened[-1].execute("SELECT 1")


def test_sletning_mellem_valg_og_indsættelse_respekteres(prompt, monkeypatch):
    def purge(res, **kw):
        assert prompt.execute("SELECT delivery FROM contextual_resolution_turns").fetchone() == ("selected",)
        prompt.execute("DELETE FROM chat_sessions")
        prompt.execute("DELETE FROM contextual_resolution_turns")
        return res

    monkeypatch.setattr(chat, "filtrer_dubletter", purge)
    chat.build_chat_mode_contract_section("drivhuset", session_id="s")
    assert not prompt.execute("SELECT 1 FROM contextual_resolution_turns").fetchone()


def test_stopure_paa_begge_uden_beskedtekst(prompt, capsys):
    for build in (chat.build_chat_mode_contract_section, code.build_code_mode_contract_section):
        build("drivhuset privattekst", session_id="s")
    lines = capsys.readouterr().err.splitlines()
    for prefix in ("contextual-resolution-timing ", "contextual-resolution-code-timing "):
        line = next(line for line in lines if line.startswith(prefix))
        assert "privattekst" not in line and "drivhuset" not in line
        for key in ("aktuel", "source:samtalespor", "source:runtime-tråd", "formatering", "fase"):
            assert f"{key}_ms=" in line
        if prefix == "contextual-resolution-timing ":
            for key in ("prior", "valg", "indsat", "valg_laas", "indsat_laas", "valg_commit", "indsat_commit"):
                assert f"{key}_ms=" in line


def test_filskift_indlejring_og_arbejdstraad(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    from contextvars import copy_context
    from core.services.contextual_resolution_db import current_prompt, prompt_database

    path = tmp_path / "live.db"
    for version, filename in enumerate([path, tmp_path / "new.db"], 1):
        db = sqlite3.connect(filename)
        db.execute(f"PRAGMA user_version={version}")
        db.close()
    with prompt_database() as first:
        old = first.connect(str(path))
        with prompt_database() as nested:
            assert current_prompt() is nested
            assert nested.connect(str(path)) is not old
        assert current_prompt() is first
        with ThreadPoolExecutor(1) as pool:
            assert pool.submit(copy_context().run, current_prompt).result() is None
        (tmp_path / "new.db").replace(path)
        assert first.connect(str(path)).execute("PRAGMA user_version").fetchone() == (2,)
        with pytest.raises(sqlite3.ProgrammingError):
            old.execute("SELECT 1")
    assert current_prompt() is None
