"""The model-facing surface: `activate_side_task` (next_step, continue_in_session, max_waves, scope) and `list_side_tasks`."""
from __future__ import annotations

import pytest

from core.services import side_task_tools as tools
from core.services import side_tasks, task_continuation as tc

OWNER, WS, SESSION, CHAT_SESSION = "owner-1", "ws-tools", "code-tools-1", "chat-tools-1"


def _seed_tools_sql() -> None:
    import hashlib
    from datetime import UTC, datetime
    from core.runtime import db, db_core, db_inbox
    from core.services.chat_sessions import _sikr_flag_kolonner

    db_inbox._skema_klar = False
    if hasattr(db, "init_db"):
        db.init_db()
    now = datetime.now(UTC).isoformat()
    email_h = hashlib.sha256(f"{OWNER}@tools.test".encode()).hexdigest()
    with db_core.connect() as conn:
        _sikr_flag_kolonner(conn)
        def _ins(tbl: str, vals: dict) -> None:
            cols = conn.execute(f"PRAGMA table_info({tbl})").fetchall()
            row = {}
            for col in cols:
                n, ct, nn, df, pk = col[1], (col[2] or "").upper(), col[3], col[4], col[5]
                if n in vals:
                    row[n] = vals[n]
                elif pk and "INT" in ct:
                    continue
                elif nn and df is None:
                    row[n] = 0 if "INT" in ct or "REAL" in ct else (now if n.endswith("_at") else "")
            ks = list(row.keys())
            conn.execute(f"INSERT INTO {tbl} ({','.join(ks)}) VALUES ({','.join('?' * len(ks))})",
                         [row[k] for k in ks])
        if not conn.execute("SELECT 1 FROM users WHERE user_id=?", (OWNER,)).fetchone():
            _ins("users", {"user_id": OWNER, "workspace": WS, "role": "owner",
                           "email_hash": email_h, "email_enc": f"enc:{OWNER}",
                           "name": "Tools Owner", "deleted_at": None, "created_at": now, "updated_at": now})
        for sid, kind, title, wk, wr in (
            (SESSION, "code", "Code Tools", "repo", "/tmp/ws-tools"),
            (CHAT_SESSION, "chat", "Chat Tools", "", ""),
        ):
            if not conn.execute("SELECT 1 FROM chat_sessions WHERE session_id=?", (sid,)).fetchone():
                _ins("chat_sessions", {"session_id": sid, "owner_user_id": OWNER, "kind": kind,
                                       "title": title, "archived": 0, "workspace_kind": wk,
                                       "workspace_root": wr, "created_at": now, "updated_at": now})
        conn.commit()


@pytest.fixture(autouse=True)
def world(isolated_runtime, monkeypatch):
    _seed_tools_sql()
    store: list = []
    monkeypatch.setattr(side_tasks, "load_json", lambda _k, _d: list(store))
    monkeypatch.setattr(side_tasks, "save_json", lambda _k, items: store.__setitem__(slice(None), items))
    monkeypatch.setattr(tc, "_owner_user_id", lambda: OWNER)
    import core.identity.workspace_context as wc
    import core.services.session_context_resolve as scr
    state = {"actor": OWNER, "session": SESSION}
    monkeypatch.setattr(wc, "current_user_id", lambda: state["actor"])
    monkeypatch.setattr(scr, "aktiv_session_id", lambda standard="": state["session"])
    monkeypatch.setattr(scr, "aktivt_run_id", lambda standard="": "visible-run-1")
    return state


def new_task(owner=OWNER) -> str:
    return side_tasks.flag(title="Opgave", prompt="Gør det", owner_user_id=owner, session_id=SESSION)["side_task_id"]


def test_activating_with_continue_in_session_switches_it_on_for_the_authenticated_user_only():
    sid = new_task()
    out = tools._exec_activate_side_task({"side_task_id": sid, "status": "running", "next_step": "Skriv A", "continue_in_session": True,
                                          "max_waves": 3, "scope": "kun A"})
    assert out["status"] == "ok" and out["continuation"]["status"] == "ok"
    task = side_tasks.get(sid)
    assert task["next_step"] == "Skriv A"
    assert (task["continuation"]["authorised_by"], task["continuation"]["max_waves"], task["continuation"]["scope"]) == (OWNER, 3, "kun A")


def test_the_model_cannot_authorise_on_behalf_of_someone_else(world):
    """The actor is the session's authenticated user (runtime). A user who does not own the task cannot switch it on."""
    sid = new_task(owner="user-9")
    world["actor"] = "user-8"
    out = tools._exec_activate_side_task({"side_task_id": sid, "status": "running", "continue_in_session": True})
    assert out["status"] == "ok" and out["continuation"]["status"] == "error" and "kun ejeren" in out["continuation"]["error"]
    assert not (side_tasks.get(sid).get("continuation") or {}).get("enabled")
    world["actor"] = ""                                                            # no authenticated user at all
    out = tools._exec_activate_side_task({"side_task_id": sid, "status": "running", "continue_in_session": True})
    assert out["continuation"]["status"] == "error" and "autentificeret" in out["continuation"]["error"]


def test_continuation_is_refused_for_a_task_that_is_not_being_worked_on():
    sid = new_task()
    out = tools._exec_activate_side_task({"side_task_id": sid, "status": "paused", "reason": "venter", "continue_in_session": True})
    assert out["continuation"]["status"] == "error" and "aktiv opgave" in out["continuation"]["error"]


def test_continue_in_session_false_switches_it_off_and_pausing_stops_everything():
    sid = new_task()
    tools._exec_activate_side_task({"side_task_id": sid, "status": "running", "continue_in_session": True})
    assert side_tasks.get(sid)["continuation"]["enabled"] is True
    out = tools._exec_activate_side_task({"side_task_id": sid, "status": "running", "continue_in_session": False, "reason": "ejeren vil selv styre"})
    assert out["continuation"]["status"] == "ok"
    cont = side_tasks.get(sid)["continuation"]
    assert cont["enabled"] is False and cont["last_reason"].startswith("disabled:")


def test_next_step_alone_does_not_touch_continuation_and_is_allowed_while_running():
    sid = new_task()
    tools._exec_activate_side_task({"side_task_id": sid, "status": "running"})
    out = tools._exec_activate_side_task({"side_task_id": sid, "status": "running", "next_step": "  Kør testene  "})
    assert out["status"] == "ok" and "continuation" not in out
    assert side_tasks.get(sid)["next_step"] == "Kør testene" and not side_tasks.get(sid).get("continuation")


def test_a_failed_transition_never_changes_continuation_state():
    out = tools._exec_activate_side_task({"side_task_id": "side-nope", "status": "running", "continue_in_session": True, "next_step": "x"})
    assert out["status"] == "error"


def test_list_side_tasks_shows_the_continuation_line_only_for_tasks_that_have_it():
    on, off = new_task(), new_task()
    tools._exec_activate_side_task({"side_task_id": on, "status": "running", "next_step": "Skridt 2", "continue_in_session": True})
    items = {i["side_task_id"]: i for i in tools._exec_list_side_tasks({})["side_tasks"]}
    assert "bølge 0/5" in items[on]["fortsaettelse"] and "Skridt 2" in items[on]["fortsaettelse"]
    assert "fortsaettelse" not in items[off]


def test_the_tool_definition_documents_the_new_arguments_and_the_limits():
    [d] = [t for t in tools.SIDE_TASK_TOOL_DEFINITIONS if t["function"]["name"] == "activate_side_task"]
    props = d["function"]["parameters"]["properties"]
    assert {"next_step", "continue_in_session", "max_waves", "scope"} <= set(props)
    text = d["function"]["description"]
    assert "never new mandate" in text and "owner" in text and "max_waves" in text


def test_a_model_supplied_session_id_cannot_authorise_continuation_for_another_conversation():
    """The tool binds `arbejds_session` from its argument; `enable` must compare against the RUNTIME session, so naming another
    conversation never enables anything (reviewed 8/12-2026: the check used to be circular)."""
    sid = new_task()
    out = tools._exec_activate_side_task({"side_task_id": sid, "status": "running", "session_id": "chat-someone-elses", "continue_in_session": True})
    assert out["status"] == "ok" and out["continuation"]["status"] == "error" and "ikke i denne samtale" in out["continuation"]["error"]
    assert not (side_tasks.get(sid).get("continuation") or {}).get("enabled")


def test_calling_the_tool_again_with_a_bigger_cap_changes_nothing():
    sid = new_task()
    tools._exec_activate_side_task({"side_task_id": sid, "status": "running", "continue_in_session": True, "max_waves": 2})
    out = tools._exec_activate_side_task({"side_task_id": sid, "status": "running", "continue_in_session": True, "max_waves": 10})
    assert out["continuation"]["note"].startswith("allerede godkendt")
    assert side_tasks.get(sid)["continuation"]["max_waves"] == 2


def test_continuation_denied_in_chat_and_unbound_sessions(world):
    world["session"] = CHAT_SESSION
    chat_sid = side_tasks.flag(title="Chat", prompt="Gør det", owner_user_id=OWNER, session_id=CHAT_SESSION)["side_task_id"]
    denied = tools._exec_activate_side_task({"side_task_id": chat_sid, "status": "running", "continue_in_session": True})
    assert denied["continuation"]["status"] == "error" and denied["continuation"]["code"] == "SOURCE_POLICY_DENIED"
    assert not (side_tasks.get(chat_sid).get("continuation") or {}).get("enabled")

    world["session"] = "sess-unbound-missing"
    unbound_sid = side_tasks.flag(title="Unbound", prompt="Gør det", owner_user_id=OWNER, session_id="sess-unbound-missing")["side_task_id"]
    unb = tools._exec_activate_side_task({"side_task_id": unbound_sid, "status": "running", "continue_in_session": True})
    assert unb["continuation"]["status"] == "error" and unb["continuation"]["code"] == "INVALID_SCOPE"
    assert not (side_tasks.get(unbound_sid).get("continuation") or {}).get("enabled")
