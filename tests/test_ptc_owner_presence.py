"""An external owner and their canonical Code session, without global presence."""
from datetime import UTC, datetime, timedelta

import pytest

from core.identity import users, workspace_context as wc
from core.runtime import db
from core.services import chat_sessions, ptc_dispatch, run_autonomy_context as autonomy, workspace_trust
from core.services.prompt_sections.ptc_toolbox import ptc_toolbox_section
from core.services.ptc_bridge import Call
from core.tools.autonomous_tool_policy import presence_for_run
from tests.test_db_agent_integration_alias import identity
from tests.test_ptc_bash_read import visible  # noqa: F401

pytestmark = pytest.mark.strikt_session_ejer


@pytest.fixture
def bound(visible, tmp_path, monkeypatch):  # noqa: F811
    from core.services.visible_run_types import VisibleRun

    ctx, root = visible
    monkeypatch.setattr(users, "_users_file", lambda: tmp_path / "users.json")
    identity("account", "tester", "default", "owner")
    identity("second", "member", "another", "member")
    sid = chat_sessions.create_chat_session(kind="code", workspace_kind="container", workspace_root="repo")["id"]
    ctx.session_id = sid
    wc.set_session_id(sid)
    workspace_trust.set_trusted("tester", "container", "repo", True)
    now = datetime.now(UTC).isoformat()
    with db.connect() as conn:
        assert conn.execute("SELECT owner_user_id FROM chat_sessions WHERE session_id=?", (sid,)).fetchone()[0] == "account"
        conn.execute("""INSERT INTO visible_runs
            (run_id,lane,provider,model,status,started_at,finished_at,session_id,user_id,tool_scope)
            VALUES (?, 'primary','local','test','running',?,'',?,'tester','code')""", (ctx.run_id, now, sid))
        conn.execute("""INSERT INTO chat_messages
            (message_id,session_id,role,content,created_at,user_id,encrypted)
            VALUES ('m',?,'user','Count lines',?,'tester',0)""", (sid, now))
        conn.commit()
    run = VisibleRun(ctx.run_id, "primary", "local", "test", "Count lines", sid, user_id="tester", tool_scope="code")
    with autonomy.run_identity_scope(ctx.run_id):
        token = autonomy.set_user_present(presence_for_run(run))
        try:
            assert not autonomy.user_present()
            yield ctx, root, run
        finally:
            autonomy.reset_user_present(token)


def test_code_owner_alias_visible_to_model_and_executes_only_structured_reads(bound):
    from core.services.ptc_run_code import _exec_run_code

    ctx, root, _ = bound
    assert "tools.bash_read({" in ptc_toolbox_section(session_id=ctx.session_id)
    assert "bash" not in ptc_dispatch.bindings_for(ctx)
    script = f"""
    const path = '{root}/log';
    const rows = await Promise.all(['lines','bytes'].map(op => tools.bash_read({{op,path}})));
    inspect(rows.map(r => parseInt(r.text)));
    """
    token = autonomy.set_round_key(ctx.round_key)
    try:
        result = _exec_run_code({"code": script, "description": "Count files", "_runtime_tool_use_id": "batch"})
    finally:
        autonomy.reset_round_key(token)
    assert result["status"] == "ok", result
    assert result["inspected"] == [[3, 19]], result
    assert result["subcalls"] == 2
    assert not autonomy.user_present()


@pytest.mark.parametrize("reason", [
    "locked", "wrong_stamp", "wrong_user", "stale", "another_author", "external_channel",
    "ambiguous", "deleted", "muted", "unreadable", "terminal", "chat", "untrusted",
    "missing_run", "autonomous", "wakeup", "operator", "missing_owner",
])
def test_recheck_on_dispatch_even_after_binding(bound, reason, monkeypatch):
    ctx, root, _ = bound
    assert "bash_read" in ptc_dispatch.bindings_for(ctx)
    dispatch = ptc_dispatch.build_dispatch(ctx, execute=lambda *_: pytest.fail("unexpected execution"))
    if reason == "ambiguous":
        identity("third", "tester", "another", "member", record=False)
    elif reason == "missing_owner":
        monkeypatch.setattr(users, "load_users", lambda: [])
    elif reason == "wakeup":
        monkeypatch.setattr(autonomy, "current_origin", lambda: "inbox")
    elif reason == "autonomous":
        monkeypatch.setattr(autonomy, "is_autonomous", lambda: True)
    elif reason == "operator":
        monkeypatch.setattr("core.services.operator_channel.server_read_allowed", lambda sid: False)
    else:
        changes = {
            "locked": "UPDATE chat_sessions SET locked=1",
            "wrong_stamp": "UPDATE chat_sessions SET owner_user_id='second'",
            "wrong_user": "UPDATE visible_runs SET user_id='member'",
            "stale": "UPDATE chat_messages SET created_at=?",
            "another_author": "UPDATE chat_messages SET user_id='member'",
            "external_channel": "UPDATE chat_sessions SET title='Discord: test'",
            "deleted": "UPDATE users SET deleted_at='t' WHERE user_id='account'",
            "muted": "UPDATE users SET muted=1 WHERE user_id='account'",
            "unreadable": "UPDATE users SET discord_id_enc=x'00' WHERE user_id='second'",
            "terminal": "UPDATE visible_runs SET status='completed'",
            "chat": "UPDATE visible_runs SET tool_scope='chat'",
            "untrusted": "DELETE FROM workspace_trust",
            "missing_run": "DELETE FROM visible_runs",
        }
        with db.connect() as conn:
            conn.execute(changes[reason], ((datetime.now(UTC)-timedelta(hours=1)).isoformat(),)
                         if reason == "stale" else ())
            conn.commit()
    assert "bash_read" not in ptc_dispatch.bindings_for(ctx)
    assert not dispatch(Call(1, "bash_read", {"op": "lines", "path": str(root / "log")})).ok



def test_alias_reaches_full_and_lean_prompts_without_setting_general_presence(bound, monkeypatch):
    from core.services import visible_runs
    from core.services.ollama_visible_prompt import serialize_ollama_chat_messages
    from core.services.visible_followup_lean import build_lean_base_messages

    ctx, _, run = bound
    monkeypatch.setattr("core.context.compact_llm._call_cheap_no_groq", lambda *a, **kw: None)
    monkeypatch.setattr("core.services.memory_search._embed_ollama", lambda texts: None)
    for phase in ("initial", "post_tool"):
        messages = serialize_ollama_chat_messages(visible_runs._build_visible_input_with_scope(
            "code", run.user_message, session_id=ctx.session_id, caller_phase=phase,
            provider="deepseek", model="deepseek-v4-flash",
        ))
        lean, _ = build_lean_base_messages(messages)
        for view in (messages, lean):
            assert any("tools.bash_read({" in m["content"] for m in view if m["role"] == "system")
    assert not autonomy.user_present()


def test_alias_not_inherited_by_child_or_different_run(bound, monkeypatch):
    ctx, _, _ = bound
    with autonomy.run_identity_scope("other"):
        assert "bash_read" not in ptc_dispatch.bindings_for(ctx)
    monkeypatch.setattr("core.runtime.db_agent_lease.er_i_agent_koersel", lambda: True)
    assert "bash_read" not in ptc_dispatch.bindings_for(ctx)


def test_detached_ptc_requires_both_verified_request_and_live_owner(bound):
    from types import SimpleNamespace
    from core.services import ptc_bash_read, ptc_native_bash, ptc_owner_presence as presence

    ctx, root, _ = bound
    sid = ctx.session_id
    actor = "tester"
    state = SimpleNamespace(
        jarvis_role="owner", jarvis_user_id="account",
        jarvis_token_metadata={"status": "verified", "principal": "account"},
    )
    request = SimpleNamespace(state=state)

    def project():
        return ptc_bash_read.project("owner", "code", sid)

    workspace_trust.clear_trust_context()
    token = autonomy.set_user_present(True)
    try:
        assert project() is None
        for reason in ("unsigned", "wrong_role", "different_session", "different_run", "wrong_account", "ok"):
            state.jarvis_token_metadata["status"] = "missing" if reason == "unsigned" else "verified"
            state.jarvis_role = "member" if reason == "wrong_role" else "owner"
            state.jarvis_user_id = "second" if reason == "wrong_account" else "account"
            state.jarvis_token_metadata["principal"] = state.jarvis_user_id
            marker = presence.capture_request(request, sid, actor, enabled=True)
            try:
                assert project() is None  # pending request is not a producer
                presence.bind_producer("other" if reason == "different_session" else sid,
                                       actor, "other" if reason == "different_run" else ctx.run_id)
                if reason != "ok":
                    assert project() is None
                    assert not ptc_native_bash.available("owner", "code", sid)
                    continue
                assert project() == root
                assert ptc_native_bash.available("owner", "code", sid)
                assert not ptc_native_bash.available("owner", "chat", sid)
                assert not ptc_native_bash.available("member", "code", sid)
                assert not workspace_trust.current_trust_context()
                workspace_trust.set_trust_context(kind="container", root="repo", trusted=False)
                assert project() is None
                workspace_trust.clear_trust_context()
                workspace_trust.set_trusted(actor, "container", "repo", False)
                assert project() is None
                assert not ptc_native_bash.available("owner", "code", sid)
            finally:
                presence.reset_request(marker)
    finally:
        autonomy.reset_user_present(token)


def test_missing_request_emits_only_a_fixed_reason(bound, caplog, monkeypatch):
    import logging
    from core.services import ptc_bash_read, ptc_owner_presence

    ctx, root, _ = bound
    workspace_trust.clear_trust_context()
    token = ptc_owner_presence.capture_request(None, ctx.session_id, "tester", enabled=False)
    try:
        caplog.set_level(logging.INFO, logger="core.services.ptc_owner_presence")
        from types import SimpleNamespace
        monkeypatch.setattr(ptc_owner_presence, "time", SimpleNamespace(monotonic=lambda: 60))
        ptc_owner_presence._note.cache_clear()
        for _ in range(2):
            assert ptc_bash_read.project("owner", "code", ctx.session_id, for_prompt=True) is None
        reasons = [m for m in caplog.messages if m.startswith("ptc-bash-read ")]
        assert reasons == ["ptc-bash-read gate=request_missing"]
    finally:
        ptc_owner_presence.reset_request(token)
