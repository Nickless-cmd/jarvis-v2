"""V8: scheduled-registreringens fence (``mark_scheduled_task_registered``) med en KOMPLET planlagt opgave: positiv kontrol, alias-match,
tvetydighed på tværs af aliaser (fail-closed) og flag-slukket-adfærd."""
from __future__ import annotations

import json

import pytest

from core.runtime import db_inbox_alias
from core.runtime import db_scheduled_tasks as db_st
from core.services import inbox_identity as ident
from core.services import scheduled_tasks
from core.tools import scheduled_task_tools
from tests.test_reminder_inbox_slice import (  # noqa: F401  (fixture + helpers)
    _auth_ctx, _backdate_task_due, _fetch_task, reminder_env)

ALIAS1, ALIAS2 = "bjorn-legacy-1", "bjorn-legacy-2"


@pytest.fixture
def sched(reminder_env, monkeypatch):
    """En registreret reminder (rigtig kilde, rigtig inbox-række) som derefter sættes tilbage til «pending» så registreringsfencen kan
    køres igen under kontrollerede ejer-id'er."""
    from core.runtime.db_core import connect
    flag = {"on": False}
    state = {"tok": {"bjorn": "bjorn", ALIAS1: "bjorn", ALIAS2: "bjorn"}, "al": ("bjorn", ALIAS1)}
    monkeypatch.setattr(ident, "resolve_canonical_identity", lambda t: state["tok"].get(str(t)) or (str(t) if str(t) in ("bjorn", "mikkel") else None))
    monkeypatch.setattr(ident, "canonical_identity_aliases", lambda k: state["al"] if str(k) == "bjorn" else (str(k),))
    monkeypatch.setattr(db_inbox_alias, "aktiv", lambda: flag["on"])
    ident.ryd_cache()
    chat = reminder_env["bjorn"]["chat_1"]
    with _auth_ctx(user_id="bjorn", workspace="bjorn", session_id=chat, role="owner"):
        res = scheduled_task_tools._exec_schedule_task({"focus": "alias-fence", "delay_minutes": 5, "delivery": "wake_current_session"})
    tid = str(res["task_id"])
    _backdate_task_due(tid)
    scheduled_tasks._fire_due_tasks()
    task = _fetch_task(tid)
    assert task["status"] == "registered"
    kid = task["inbox_kilde_id"]
    with connect() as c:
        c.execute("UPDATE scheduled_tasks SET status='pending', dispatch_state='', registered_at='', inbox_kilde_id='' WHERE task_id=?", (tid,))
    yield type("S", (), {"tid": tid, "task": task, "kid": kid, "flag": flag, "state": state, "connect": staticmethod(connect)})
    ident.ryd_cache()


def _nu():
    from datetime import UTC, datetime
    return datetime.now(UTC).isoformat()


def _registrer(s):
    return db_st.mark_scheduled_task_registered(
        s.tid, occurrence_id=s.task["occurrence_id"], revision=int(s.task["revision"]), inbox_kilde_id=s.kid,
        registered_at=_nu(), updated_at=_nu())


def _status(s):
    return _fetch_task(s.tid)["status"]


def _kopier_til(s, bruger):
    with s.connect() as c:
        c.row_factory = __import__("sqlite3").Row
        r = dict(c.execute("SELECT * FROM inbox_items WHERE kilde_id=?", (s.kid,)).fetchone())
        r.pop("id")
        r["bruger_id"] = bruger
        c.execute(f"INSERT INTO inbox_items ({','.join(r)}) VALUES ({','.join('?' for _ in r)})", list(r.values()))


def test_positiv_kontrol_en_enkelt_inbox_raekke_registrerer_opgaven(sched):
    assert _status(sched) == "pending"
    assert _registrer(sched) is True and _status(sched) == "registered"


def test_flag_taendt_en_alias_ejet_raekke_registrerer_stadig(sched):
    sched.flag["on"] = True
    with sched.connect() as c:
        c.execute("UPDATE inbox_items SET bruger_id=? WHERE kilde_id=?", (ALIAS1, sched.kid))
    assert _registrer(sched) is True and _status(sched) == "registered"


def test_flag_slukket_en_alias_ejet_raekke_ses_ikke(sched):
    with sched.connect() as c:
        c.execute("UPDATE inbox_items SET bruger_id=? WHERE kilde_id=?", (ALIAS1, sched.kid))
    assert _registrer(sched) is False and _status(sched) == "pending"       # uændret adfærd


def test_tvetydig_kildeidentitet_paa_tvaers_af_aliaser_er_fail_closed(sched):
    sched.flag["on"] = True
    sched.state["al"] = ("bjorn", ALIAS1, ALIAS2)
    _kopier_til(sched, ALIAS1)
    _kopier_til(sched, ALIAS2)
    with sched.connect() as c:
        c.execute("DELETE FROM inbox_items WHERE kilde_id=? AND bruger_id='bjorn'", (sched.kid,))
    assert _registrer(sched) is False and _status(sched) == "pending"


def test_praecist_plus_alias_raekke_er_ogsaa_tvetydig_og_registrerer_ikke(sched):
    sched.flag["on"] = True
    _kopier_til(sched, ALIAS1)                                              # «bjorn» + alias har SAMME kilde_id
    assert _registrer(sched) is False and _status(sched) == "pending"
    sched.flag["on"] = False
    assert _registrer(sched) is True                                       # slukket: kun det præcise match tæller (som i dag)
