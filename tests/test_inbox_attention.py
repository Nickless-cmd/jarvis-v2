"""Real scoped owner receipts, with no external transport or provider."""
from datetime import datetime, UTC, timedelta
from concurrent.futures import ThreadPoolExecutor

import pytest

from tests.inbox_admission_support import world
from tests.test_nexus_inbox_adapter import nexus, exchange
from core.identity.workspace_context import reset_context, set_context
from core.runtime import db_core, db_visible
from core.services import inbox_attention as attention, inbox_gate as gate, inbox_binding as binding
from core.services.inbox_query import query_inbox
from core.tools.inbox_tools import _exec_inbox_ack as ack


@pytest.fixture
def home(world, monkeypatch):
    _, db, _, code, chat, *_ = world
    monkeypatch.setattr(gate, "_gate_tændt", lambda: True)
    monkeypatch.setattr(gate, "_foer_blok", lambda: 2)
    monkeypatch.setattr(gate, "_spor", lambda *a: None)
    with db.connect() as c:
        db_visible.ensure_visible_tables(c)
        db._ensure_skema(c)
    token = set_context(workspace_name="owner", user_id="owner", role="owner", session_id=code)
    yield code, chat
    reset_context(token)


def fail(sid, rid="run-failed", domain="code", uid="owner", status="failed", task="", attempt=0):
    ts = (datetime.now(UTC) - timedelta(seconds=100-attempt*10)).isoformat()
    with db_core.connect() as c:
        c.execute("""INSERT INTO visible_runs(run_id,session_id,user_id,lane,tool_scope,
            provider,model,status,started_at,finished_at,recovery_task_id,recovery_attempt)
            VALUES(?,?,?,'primary',?,'local','fixture',?,?,?,?,?)""",
            (rid, sid, uid, domain, status, ts, ts, task, attempt))


def mutate(turn):
    return gate.evaluer_inbox_mutation("owner", "bash", {"command": "touch x"}, tur=turn)


def detail(key):
    return query_inbox("owner", {"view": "detail", "id": key})


def test_warn_per_turn_then_block_and_ack_without_closing(home):
    fail(home[0], task="task")
    assert not mutate("1")["blokeret"]
    assert not mutate("1")["varsel"]
    assert not mutate("2")["blokeret"]
    assert not mutate("2")["blokeret"]
    blocked = mutate("3")
    key, = blocked["poster"]
    assert blocked["blokeret"] and "inbox_ack" in blocked["varsel"]
    assert not gate.evaluer_inbox_mutation("owner", "inbox_ack", {"id": key})["blokeret"]
    assert detail(key)["status"] == "ok"
    assert mutate("4")["blokeret"]
    for bad in [{}, {"action": "done"}, {"action": "answer"}, {"action": "investigate", "session_id": home[1]}]:
        assert ack({"id": key, **bad})["status"] == "error"
    assert mutate("5")["blokeret"]
    result = ack({"id": key, "action": "investigate"})
    assert result["status"] == "ok" and result["open"] and not result["settled"]
    replay = ack({"id": key, "action": "needs_owner"})
    assert replay["replayed"] and replay["action"] == "investigate"
    assert not mutate("6")["blokeret"]
    assert "stadig åben" in detail(key)["tekst"]
    fail(home[0], "later", status="completed", task="task", attempt=1)
    assert detail(key)["status"] == "ok"
    with db_core.connect() as c:
        c.execute("UPDATE visible_runs SET verified_delivery=1 WHERE run_id='later'")
    assert detail(key)["status"] != "ok"


def test_scope_and_revision_are_bound(home):
    fail(home[0])
    key, = mutate("1")["poster"]
    t = set_context(workspace_name="owner", user_id="owner", role="owner", session_id=home[1])
    try:
        assert not mutate("2")["poster"]
        assert ack({"id": key, "action": "retry"})["status"] == "error"
        fail(home[1], "chat-failure", domain="chat")
        other, = mutate("3")["poster"]
        assert other != key and ack({"id": other, "action": "needs_owner"})["open"]
    finally:
        reset_context(t)
    with db_core.connect() as c:
        c.execute("UPDATE visible_runs SET finished_at=? WHERE run_id='run-failed'",
                  (datetime.now(UTC).isoformat(),))
    assert ack({"id": key, "action": "retry"})["status"] == "error"
    assert key not in mutate("4")["poster"]


def test_foreign_cancelled_and_unrelated_runs_never_gate(home):
    fail(home[0], "wrong-owner", uid="other")
    fail(home[0], "wrong-mode", domain="chat")
    fail(home[0], "other", status="cancelled")
    fail(home[0], "interrupt", status="interrupted")
    assert not mutate("1")["poster"]


def test_revoke_after_read(home):
    fail(home[0])
    key, = mutate("turn")["poster"]
    with db_core.connect() as c:
        c.execute("UPDATE chat_sessions SET archived=1 WHERE session_id=?", (home[0],))
    assert ack({"id": key, "action": "retry"})["status"] == "error"


def test_receipt_write_is_atomic(home):
    fail(home[0])
    key, = mutate("turn")["poster"]
    with db_core.connect() as c:
        c.execute("""CREATE TRIGGER lose_receipt BEFORE UPDATE ON runtime_state_kv
            BEGIN SELECT RAISE(ABORT,'no write'); END""")
    assert ack({"id": key, "action": "retry"})["code"] == "ACK_FAILED"
    with db_core.connect() as c:
        assert not attention._state(c, key).get("ack_at")


def test_bound_nexus_receipt_keeps_original_open(world, home, nexus, monkeypatch):
    mid, post = _question(world, nexus, monkeypatch)
    key, = mutate("a")["poster"]
    before = nexus._load()[mid]
    assert ack({"id": key, "action": "answer"})["settled"] is False
    assert nexus._load()[mid] == before
    assert "stadig åben" in detail(key)["tekst"]
    assert not mutate("b")["blokeret"]
    with db_core.connect() as c:
        state = c.execute("SELECT status,afgjort_at,admission_state FROM inbox_items WHERE kilde_id=?",
                          (post["kilde_id"],)).fetchone()
        assert tuple(state) == ("aaben", "", "bound")


def test_unbound_messages_do_not_block_any_owner_session(world, home, nexus):
    exchange(world, nexus, reply_override="nxm_unbound")
    assert not mutate("1")["poster"]


def _question(world, nexus, monkeypatch):
    from core.services import nexus_inbox_adapter as adapter
    original = nexus.post_to_jarvis
    def question(*args, **kw):
        kw["message_type"] = "question"
        return original(*args, **kw)
    with monkeypatch.context() as m:
        m.setattr(nexus, "post_to_jarvis", question)
        mid, _, _ = exchange(world, nexus)
    return mid, adapter.submit(nexus._load()[mid], owner="owner")["post"]


def test_only_signed_answer_for_same_message_counts(world, home, nexus, monkeypatch):
    from core.services import nexus_attention
    mid, post = _question(world, nexus, monkeypatch)
    key, = mutate("a")["poster"]
    assert ack({"id": key, "action": "answer"})["open"]
    assert not mutate("b")["poster"]
    assert nexus_attention.noter_laest(mid)
    assert detail(key)["status"] == "ok"
    response = nexus.post_to_principal(recipient="external:chatgpt", message_type="answer",
        summary="The source records establish that the job completed.", reply_to=mid, thread_id="shared-room",
        idempotency_key="scoped-answer")
    assert response["status"] == "ok"
    assert detail(key)["status"] != "ok"
    data = nexus._load()
    data[response["message_id"]]["delivery_status"] = "delivery_failed"
    nexus._save(data)
    assert detail(key)["status"] == "ok"
    data[response["message_id"]]["delivery_status"] = "stored"
    data[response["message_id"]]["reply_to"] = "different"
    nexus._save(data)
    assert detail(key)["status"] == "ok"


def test_same_turn_never_spends_all_reminders(home):
    for i in range(7):
        fail(home[0], f"run-{i}")
    first = mutate("one")
    second = mutate("one")
    assert len(first["poster"]) == 5 and len(second["poster"]) == 2
    assert not mutate("one")["poster"]
    with db_core.connect() as c:
        assert all(attention._state(c, key)["count"] == 1 for key in first["poster"] + second["poster"])


def test_missing_recovery_tool_and_read_only(home, monkeypatch):
    fail(home[0])
    monkeypatch.setattr(gate, "_flugtvej_findes", lambda: False)
    assert not gate.evaluer_inbox_mutation("owner", "inbox", {})["blokeret"]
    assert not gate.evaluer_inbox_mutation("owner", "bash", {"command": "ls"})["blokeret"]
    assert mutate("a")["status"] == "missing_recovery_tool"


def test_concurrent_receipts_record_one_choice(home):
    fail(home[0])
    key, = mutate("one")["poster"]

    def receive(action):
        token = set_context(workspace_name="owner", user_id="owner", role="owner", session_id=home[0])
        try:
            return ack({"id": key, "action": action})
        finally:
            reset_context(token)

    with ThreadPoolExecutor(2) as pool:
        a, b = pool.map(receive, ["investigate", "retry"])
    assert a["replayed"] != b["replayed"]
    assert a["action"] == b["action"] and a["open"] and b["open"]


def test_finding_requires_explicit_obligation(world, home, nexus, monkeypatch):
    from core.services import nexus_inbox_adapter, nexus_response_gate, nexus_attention
    mid, _, _ = exchange(world, nexus)
    nexus_inbox_adapter.submit(nexus._load()[mid], owner="owner")
    assert not mutate("one")["poster"]
    rec = dict(message_id=mid, principal="external:chatgpt", thread_id="shared-room",
               obligation_open=True, obligation_created_at=1)
    monkeypatch.setattr(nexus_response_gate, "_load", lambda: {mid: rec})
    key, = mutate("two")["poster"]
    assert ack({"id": key, "action": "investigate"})["open"]
    assert nexus_attention.noter_behandlet_batch([mid], response_ref="receipt", bevis="Only seen")["status"] == "ok"
    assert detail(key)["status"] == "ok"
    response = nexus.post_to_principal(recipient="external:chatgpt", message_type="answer",
        summary="The source records establish that the job completed.", reply_to=mid, thread_id="shared-room",
        idempotency_key="scoped-terminal")
    rec.update(terminal_reply_id=response["message_id"], obligation_open=False, communicatively_closed=True,
               work_status="pending")
    assert detail(key)["status"] == "ok"
    rec.update(work_status="completed")
    assert detail(key)["status"] != "ok"
