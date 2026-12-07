"""agent_delivery_continuation — udskilt fra agent_runtime_spawn (Boy Scout).

Adfærden er pinnet i ``test_delivery_outcome.py``; her pinnes selve udskilningen:
de gamle navne skal stadig findes og være SAMME objekter, ellers brækker de
kaldere der importerer fra ``agent_runtime_spawn``.
"""
from __future__ import annotations

import pytest

from core.services import agent_delivery_continuation as dc
from core.services import agent_runtime_spawn as spawn


@pytest.mark.parametrize("navn", [
    "_MAX_DELIVERY_CONTINUATIONS",
    "_delivery_continue",
    "_delivery_verdict_outcome",
    "_fortsaettelser_brugt",
])
def test_de_gamle_navne_er_re_eksporteret_som_samme_objekt(navn):
    assert getattr(spawn, navn) is getattr(dc, navn)


def test_spawn_er_under_graensen_efter_udskilningen():
    import inspect
    assert len(inspect.getsource(spawn).splitlines()) < 2000


# ── R4 (review 7/12-2026): fortsættelsesloftet tælles pr. OPGAVE, fejler lukket ──
import sqlite3  # noqa: E402
from contextlib import contextmanager  # noqa: E402


@pytest.fixture
def db(monkeypatch):
    """Rigtig sqlite med præcis de kolonner tællingen læser — ikke en fake der svarer
    det samme uanset SQL'en."""
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute(
        "CREATE TABLE agent_assignments (assignment_id TEXT PRIMARY KEY, agent_id TEXT, "
        "owner_user_id TEXT, origin_session_id TEXT, operation TEXT, idempotency_key TEXT)")

    @contextmanager
    def _connect():
        yield conn

    monkeypatch.setattr("core.runtime.db_core.connect", _connect)
    return conn


def _asg(conn, aid, *, operation="dispatch", key="", agent="a1", owner="bjorn", sess="s1"):
    conn.execute("INSERT INTO agent_assignments VALUES (?,?,?,?,?,?)",
                 (aid, agent, owner, sess, operation, key))


def _brugt(aid):
    return dc._fortsaettelser_brugt(owner_user_id="bjorn", origin_session_id="s1",
                                    agent_id="a1", assignment_id=aid)


def test_r4_taelleren_foelger_kaeden_for_netop_denne_opgave(db):
    _asg(db, "A")
    _asg(db, "B", operation="delivery_continue", key="delivery-continue:A:1")
    _asg(db, "C", operation="delivery_continue", key="delivery-continue:B:2")
    assert (_brugt("A"), _brugt("B"), _brugt("C")) == (0, 1, 2)


def test_r4_en_genbrugt_agent_arver_ikke_en_tidligere_opgaves_forsoeg(db):
    """Før talte loftet (owner, session, agent) — en agent der allerede havde brugt
    sine to fortsættelser på opgave 1 fik opgave 2's FØRSTE `partial` lukket."""
    _asg(db, "A1")
    _asg(db, "B1", operation="delivery_continue", key="delivery-continue:A1:1")
    _asg(db, "C1", operation="delivery_continue", key="delivery-continue:B1:2")
    _asg(db, "A2")  # ny opgave, samme agent og session
    assert _brugt("A2") == 0
    assert _brugt("C1") == 2


def test_r4_en_kaede_i_en_anden_session_eller_hos_en_anden_ejer_taeller_ikke(db):
    _asg(db, "A")
    _asg(db, "B", operation="delivery_continue", key="delivery-continue:A:1", owner="anden")
    assert _brugt("B") == 0, "rækker uden for ejeren må ikke kunne forlænge kæden"


def test_r4_en_laesefejl_fejler_lukket_og_lukker_runnet(monkeypatch):
    """`return 0` ved fejl betød «ingen brugt» — loftet åbnet af en fejl. Nu kastes der,
    og `_delivery_continue` lukker runnet som ikke løst frem for at fortsætte."""
    from core.runtime import db_agent_contract as dcon
    from core.runtime import db_agent_runtime as dr
    from core.services import agent_contract_service as svc

    @contextmanager
    def _knækket():
        raise sqlite3.OperationalError("database is locked")
        yield  # pragma: no cover

    monkeypatch.setattr("core.runtime.db_core.connect", _knækket)
    with pytest.raises(sqlite3.OperationalError):
        _brugt("A")

    kaldt: list = []
    monkeypatch.setattr(dcon, "open_assignment_for_agent",
                        lambda aid: {"assignment_id": "A", "owner_user_id": "bjorn",
                                     "origin_session_id": "s1", "goal": "g"})
    monkeypatch.setattr(dr, "get_agent_registry_entry", lambda aid: {"budget_tokens": 0})
    monkeypatch.setattr(svc, "followup_agent", lambda **k: kaldt.append(k) or {"status": "accepted"})
    assert dc._delivery_continue("a1", {"delivery_reason": "mangler X"}) == (
        "declined", "DELIVERY_NOT_SOLVED", "delivery")
    assert kaldt == [], "der blev startet en fortsættelse trods en ulæselig tæller"


def test_r4_idempotency_conflict_betyder_at_fortsaettelsen_allerede_findes(monkeypatch):
    """Nøglen er assignment+løbenummer; en konflikt kommer kun af at digesten (som
    rummer det resterende budget) afveg mellem to udløsninger af SAMME fortsættelse.
    Den skal ikke lukke et run, hvis fortsættelse allerede kører."""
    from core.runtime import db_agent_contract as dcon
    from core.runtime import db_agent_runtime as dr
    from core.services import agent_contract_service as svc

    monkeypatch.setattr(dcon, "open_assignment_for_agent",
                        lambda aid: {"assignment_id": "A", "owner_user_id": "bjorn",
                                     "origin_session_id": "s1", "goal": "g"})
    monkeypatch.setattr(dr, "get_agent_registry_entry", lambda aid: {"budget_tokens": 0})
    monkeypatch.setattr(dc, "_fortsaettelser_brugt", lambda **k: 0)
    for svar, forventet in (
        ({"status": "error", "error_code": "IDEMPOTENCY_CONFLICT"}, ("", "", "")),
        ({"status": "error", "error_code": "POLICY_DENIED"},
         ("declined", "DELIVERY_NOT_SOLVED", "delivery")),
    ):
        monkeypatch.setattr(svc, "followup_agent", lambda svar=svar, **k: svar)
        assert dc._delivery_continue("a1", {"delivery_reason": "r"}) == forventet
