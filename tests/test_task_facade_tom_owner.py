"""Task-facaden: en TOM owner maa ikke goere vaerktoejet ubrugeligt (26/10-2026).

Maalt 26/10-2026 efter en genstart: `current_user_id()` er tom i runtime-processen,
fordi ContextVar'en saettes i API'ets middleware og ikke i runtime-turen. Facaden
sammenlignede `session_owner != owner` og afviste derfor HVERT `Task`-kald med
"sessionen tilhoerer en anden ejer" — ogsaa fra ejerens egen session.

Vaernet skal stadig lukke den vej der betyder noget: en IKKE-tom owner der afviger
fra sessionens ejer. Denne test er et par — begge sider maa vaere sande.

Testen bruger en RIGTIG sqlite-motor med egne raekker (in-memory), ikke en stub:
en fake der svarer ens uanset SQL kan ikke se om `WHERE session_id=?` rammer den
rige session. Det var praecis den fejl der gjorde den foerste udgave af denne test
groen af den forkerte grund — conftest's prod-DB-shield pegede `connect()` paa en
tom database, saa testen maalte shield'en og ikke logikken.
"""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager

import pytest

from core.services.agent_task_facade import _session_scope
from core.runtime.config import PROJECT_ROOT

SESSION = "chat-test-session"
EJER = "1246415163603816499"
FREMMED = "999999999999999999"


def _conn_with(rows: list[tuple[str, str, str, str]]) -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute(
        "CREATE TABLE chat_sessions ("
        " session_id TEXT PRIMARY KEY, owner_user_id TEXT,"
        " workspace_kind TEXT, workspace_root TEXT)"
    )
    conn.executemany(
        "INSERT INTO chat_sessions VALUES (?,?,?,?)", rows
    )
    return conn


@contextmanager
def _patched(monkeypatch, rows):
    """Peg facadens `connect()` paa en in-memory base med praecis disse raekker."""
    conn = _conn_with(rows)

    @contextmanager
    def _fake_connect():
        yield conn

    import core.runtime.db as db_mod

    monkeypatch.setattr(db_mod, "connect", _fake_connect)
    monkeypatch.setattr(
        db_mod, "_ensure_chat_session_workspace_columns", lambda _c: None
    )
    yield conn
    conn.close()


def test_tom_owner_arver_sessionens_ejer(monkeypatch):
    """Regressionen: tom ContextVar gav 'sessionen tilhoerer en anden ejer'."""
    with _patched(monkeypatch, [(SESSION, EJER, "workstation", "/media/projects/jarvis-v2")]):
        kind, root = _session_scope("", SESSION)
    assert kind == "workstation"
    assert root == "/media/projects/jarvis-v2"


def test_rigtig_owner_virker_uændret(monkeypatch):
    with _patched(monkeypatch, [(SESSION, EJER, "workstation", "/media/projects/jarvis-v2")]):
        kind, root = _session_scope(EJER, SESSION)
    assert kind == "workstation"


DISCORD = "1246415163603816499"


def test_discord_id_og_kanonisk_principal_er_samme_ejer(monkeypatch):
    """24/12-2026: tool-konteksten stempler Discord-id'et, mens sessionens raekke
    baerer den kanoniske principal. Samme person — maa ikke afvises.

    Maalt: tool.completed bar owner=1246415163603816499 mens
    chat_sessions.owner_user_id var cec46ec0..., og HVERT Task-kald fik
    «sessionen tilhoerer en anden ejer». Kanoniseringen er ikke en lempelse:
    en fremmed ejer kanoniserer til sig selv og afvises fortsat.
    """
    from core.services import routine_migration

    monkeypatch.setattr(
        routine_migration,
        "resolve_canonical_identity",
        lambda v: EJER if str(v) == DISCORD else (str(v) or None),
    )
    with _patched(monkeypatch, [(SESSION, EJER, "workstation", "/media/projects/jarvis-v2")]):
        kind, root = _session_scope(DISCORD, SESSION)
    assert kind == "workstation"
    assert root == "/media/projects/jarvis-v2"


def test_fremmed_owner_afvises_også_efter_kanonisering(monkeypatch):
    """Modprøven: kanonisering maa ikke aabne for en anden bruger."""
    from core.services import routine_migration

    monkeypatch.setattr(
        routine_migration,
        "resolve_canonical_identity",
        lambda v: EJER if str(v) == DISCORD else (str(v) or None),
    )
    with _patched(monkeypatch, [(SESSION, EJER, "workstation", "/media/projects/jarvis-v2")]):
        with pytest.raises(ValueError, match="anden ejer"):
            _session_scope(FREMMED, SESSION)


def test_fremmed_owner_afvises_stadig(monkeypatch):
    """Den ene vej vaernet SKAL lukke: en anden bruger maa ikke laane sessionen."""
    with _patched(monkeypatch, [(SESSION, EJER, "workstation", "/media/projects/jarvis-v2")]):
        with pytest.raises(ValueError, match="anden ejer"):
            _session_scope(FREMMED, SESSION)


def test_ukendt_session_falder_tilbage_til_server_repo_med_log(monkeypatch, caplog):
    """side-885e46ef01: en logisk session-etiket som 'chat' uden chat_sessions-raekke
    maa ikke give tomt workspace; den logger eksplicit og falder tilbage til server-repoet."""
    import logging

    with caplog.at_level(logging.WARNING, logger="core.services.agent_task_facade"):
        with _patched(monkeypatch, [(SESSION, EJER, "workstation", "/media/projects/jarvis-v2")]):
            assert _session_scope(EJER, "chat") == ("repo", str(PROJECT_ROOT))
            assert _session_scope(EJER, "chat-findes-ikke") == ("repo", str(PROJECT_ROOT))
    assert any("chat" in rec.getMessage() and "chat_sessions" in rec.getMessage()
               for rec in caplog.records)


def test_tom_session_giver_stadig_tom_scope(monkeypatch):
    """Helt tom session er ikke en logisk etiket — stadig fail-closed."""
    with _patched(monkeypatch, [(SESSION, EJER, "workstation", "/media/projects/jarvis-v2")]):
        assert _session_scope(EJER, "") == ("", "")


def test_task_executor_fra_session_uden_db_raekke_afvises_ikke(monkeypatch):
    """side-885e46ef01: Task(executor) fra en session uden chat_sessions-raekke
    (fx wake-run med session='chat') maa ikke afvises med workspace-fejlen."""
    import os

    from core.services import agent_contract_service as service
    from core.services import agent_task_facade as facade

    dispatched: dict = {}

    def _fake_dispatch(**kw):
        dispatched.update(kw)
        return {"status": "accepted", "agent_id": "a-wake", "assignment_id": "asg-wake", "run_id": "run-wake"}

    monkeypatch.setattr(facade, "_reserve_plan", lambda plan, **scope: None)
    monkeypatch.setattr(service, "dispatch_agent", _fake_dispatch)

    with _patched(monkeypatch, [(SESSION, EJER, "workstation", "/media/projects/jarvis-v2")]):
        plan = facade.derive(
            owner_user_id=EJER,
            origin_session_id="chat",
            parent_run_id="autonomous-wake-test",
            parent_agent_id="jarvis",
            description="Loes side-opgave",
            prompt="Undersoeg og ret fejlen i repoet",
            subagent_type="executor",
            model="",
            run_in_background=True,
        )
        out = facade.execute(
            owner_user_id=EJER,
            origin_session_id="chat",
            parent_run_id="autonomous-wake-test",
            parent_agent_id="jarvis",
            description="Loes side-opgave",
            prompt="Undersoeg og ret fejlen i repoet",
            subagent_type="executor",
            model="",
            run_in_background=True,
        )
    expected_root = os.path.realpath(str(PROJECT_ROOT))
    assert plan["writes"] is True
    assert plan["workspace"] == expected_root
    assert plan["target"] == "runtime-container"
    assert out["status"] == "accepted"
    assert dispatched["writes"] is True
    assert dispatched["workspace"] == expected_root
    assert dispatched["origin_session_id"] == "chat"


def test_where_rammer_kun_den_rige_session(monkeypatch):
    """To sessioner i samme base: opslaget maa ikke laane den forkerte ejer."""
    with _patched(
        monkeypatch,
        [
            (SESSION, EJER, "workstation", "/media/projects/jarvis-v2"),
            ("chat-anden", FREMMED, "workstation", "/tmp/anden"),
        ],
    ):
        with pytest.raises(ValueError, match="anden ejer"):
            _session_scope(FREMMED, SESSION)
        kind, root = _session_scope(FREMMED, "chat-anden")
    assert (kind, root) == ("workstation", "/tmp/anden")


def test_repo_alias_oploses(monkeypatch):
    """Desk gemmer server-roden som 'repo'; facaden skal oplose den til en sti."""
    with _patched(monkeypatch, [(SESSION, EJER, "workstation", "repo")]):
        _kind, root = _session_scope(EJER, SESSION)
    assert root == str(PROJECT_ROOT)


def test_ejerchat_uden_workspace_faar_jarvis_repoet(monkeypatch):
    """Chat-mode maa kunne sende en rigtig repo-Task uden et mode-skift."""
    with _patched(monkeypatch, [(SESSION, EJER, "", "")]):
        kind, root = _session_scope(EJER, SESSION)
    assert kind == "repo"
    assert root == str(PROJECT_ROOT)
