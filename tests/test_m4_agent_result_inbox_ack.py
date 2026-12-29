"""Real SQLite tests for M4 native inbox_ack, agent_result authority, dedicated writer TX, and gate recovery."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import sqlite3
from threading import Event
import uuid
import pytest

from tests.inbox_admission_support import world  # noqa: F401


def _seed_agent(conn: sqlite3.Connection, agent_id: str, owner: str, session_id: str) -> None:
    cols = conn.execute("PRAGMA table_info(agent_registry)").fetchall()
    names, vals = [], []
    for c in cols:
        name, ctype, notnull, dflt = c["name"], (c["type"] or "").upper(), c["notnull"], c["dflt_value"]
        if name == "agent_id":
            names.append(name); vals.append(agent_id)
        elif name == "owner_user_id":
            names.append(name); vals.append(owner)
        elif name == "owner_session_id":
            names.append(name); vals.append(session_id)
        elif name == "lifecycle_status":
            names.append(name); vals.append("available")
        elif name in ("name", "role", "status") and (notnull and dflt is None):
            names.append(name); vals.append("available" if name == "status" else agent_id)
        elif notnull and dflt is None:
            names.append(name)
            if "INT" in ctype:
                vals.append(0)
            elif name.endswith("_json"):
                vals.append("{}")
            elif name.endswith("_at"):
                vals.append("2026-01-01T00:00:00+00:00")
            else:
                vals.append("")
    marks = ",".join("?" for _ in names)
    conn.execute(f"INSERT INTO agent_registry ({','.join(names)}) VALUES ({marks})", vals)
    conn.commit()


def _make_assignment(
    owner: str, session_id: str, *,
    terminal_status: str = "failed",
    with_outbox: bool = True,
    delivery_status: str = "delivered",
) -> tuple[str, str]:
    from core.runtime import db_agent_contract as dac

    conn = dac._conn()
    agent_id = f"agt-{uuid.uuid4().hex[:8]}"
    _seed_agent(conn, agent_id, owner, session_id)
    accepted = dac.accept_assignment(
        agent_id=agent_id, owner_user_id=owner, origin_session_id=session_id, goal="verify m4",
    )
    asg_id = accepted["assignment_id"]
    msg_id = ""
    if terminal_status:
        now = dac._now_iso()
        conn.execute(
            "UPDATE agent_assignments SET status=?, terminal_at=?, updated_at=? WHERE assignment_id=?",
            (terminal_status, now, now, asg_id),
        )
        if with_outbox:
            msg_id = f"msg-{uuid.uuid4().hex[:10]}"
            conn.execute(
                "INSERT INTO agent_result_outbox "
                "(message_id, assignment_id, result_type, owner_user_id, origin_session_id, "
                "sender_agent_id, recipient_agent_id, parent_run_id, last_run_id, "
                "payload_json, delivery_status, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, 'parent', '', ?, '{}', ?, ?, ?)",
                (msg_id, asg_id, dac.RESULT_TYPE, owner, session_id,
                 agent_id, accepted["run_id"], delivery_status, now, now),
            )
        conn.commit()
    return asg_id, msg_id


def test_pooled_ack_rollback_interleave_and_no_partial_feed_ack(world, monkeypatch):
    """Production default pooling ON: nested reads cannot drop writer TX or leave partial feed ack."""
    from core.identity.workspace_context import set_context, reset_context
    from core.runtime import db_core, db_agent_contract as dac
    from core.services import agent_result_inbox_adapter as adapter, inbox_gate

    monkeypatch.setattr(db_core, "_POOL_DISABLED", False)
    _db, _db_inbox, _binding, a, _b, _state, _add = world
    t_a = set_context(workspace_name="owner", user_id="owner", session_id=a, role="owner")
    try:
        asg_id, msg_id = _make_assignment("owner", a, delivery_status="claimed_by_model_step")

        def fail_mid(stage, writer):
            if stage == "after_feed_before_outbox":
                pooled = getattr(db_core._conn_pool, "conn", None)
                assert writer is not pooled and writer.in_transaction is True
                assert not (pooled and pooled.in_transaction)
                raise sqlite3.OperationalError("injected_mid_tx")

        def fail_late(stage, writer):
            if stage == "after_outbox_before_commit":
                assert writer.in_transaction is True
                raise sqlite3.OperationalError("injected_pre_commit")

        for hook in (fail_mid, fail_late):
            r_err = adapter.acknowledge_agent_result(asg_id, _tx_hook=hook)
            assert r_err["status"] == "error" and r_err["code"] == "ACK_FAILED"
            out = db_core.connect().execute(
                "SELECT delivery_status FROM agent_result_outbox WHERE message_id=?", (msg_id,)
            ).fetchone()
            fref = db_core.connect().execute(
                "SELECT acknowledged_at FROM agent_feed_refs WHERE ref_kind='agent' AND ref_id=?", (asg_id,)
            ).fetchone()
            assert out["delivery_status"] == "claimed_by_model_step"
            assert fref is None or fref["acknowledged_at"] == ""
            assert inbox_gate.evaluer_inbox_mutation("owner", "bash", {"command": "touch x"})["blokeret"] is True
    finally:
        reset_context(t_a)

    # Competing ACK interleaving with default pooling ON: writer reservation holds across nested auth read.
    first_in_tx, release_first, second_done = Event(), Event(), Event()

    def first_ack():
        tok = set_context(workspace_name="owner", user_id="owner", session_id=a, role="owner")
        try:
            def hold(stage, writer):
                if stage == "after_auth_before_write":
                    assert writer.in_transaction is True
                    first_in_tx.set()
                    assert release_first.wait(3)
            return adapter.acknowledge_agent_result(asg_id, _tx_hook=hold)
        finally:
            reset_context(tok)

    def second_ack():
        tok = set_context(workspace_name="owner", user_id="owner", session_id=a, role="owner")
        try:
            return adapter.acknowledge_agent_result(asg_id)
        finally:
            reset_context(tok)
            second_done.set()

    with ThreadPoolExecutor(max_workers=1) as p1, ThreadPoolExecutor(max_workers=1) as p2:
        f1 = p1.submit(first_ack)
        try:
            assert first_in_tx.wait(3)
            f2 = p2.submit(second_ack)
            assert second_done.wait(0.2) is False
        finally:
            release_first.set()
        r1, r2 = f1.result(timeout=3), f2.result(timeout=3)
    assert r1["status"] == "ok" and r2["status"] == "ok"
    assert sorted([r1["replayed"], r2["replayed"]]) == [False, True]
    assert r1["acknowledged_at"] == r2["acknowledged_at"] and r1["acknowledged_at"] != ""
    assert adapter.resolve_authority(asg_id, msg_id).active is False


def test_pooled_accept_assignment_rollback_and_resolver_pure_select(world, monkeypatch):
    """Default pooling ON: accept_assignment stays atomic (no half-write) and resolver does no DDL under writer."""
    from core.identity.workspace_context import set_context, reset_context
    from core.runtime import db_core, db_agent_contract as dac
    from core.services import agent_budget, agent_result_inbox_adapter as adapter

    monkeypatch.setattr(db_core, "_POOL_DISABLED", False)
    _db, _db_inbox, binding, a, _b, _state, _add = world
    t_a = set_context(workspace_name="owner", user_id="owner", session_id=a, role="owner")
    try:
        agent_id = f"agt-{uuid.uuid4().hex[:8]}"
        _seed_agent(dac._conn(), agent_id, "owner", a)
        seen_in_tx = []

        def fail_budget(conn, _res_id, _asg_id):
            pooled = getattr(db_core._conn_pool, "conn", None)
            seen_in_tx.append((conn is not pooled, conn.in_transaction, bool(pooled and pooled.in_transaction)))
            return False

        original_bind = agent_budget.bind_in_tx
        monkeypatch.setattr(agent_budget, "bind_in_tx", fail_budget)
        with pytest.raises(dac.ContractError) as ei:
            dac.accept_assignment(
                agent_id=agent_id, owner_user_id="owner", origin_session_id=a,
                goal="must rollback atomically",
                budget={"decision": {"reservation_id": "res-fail"}},
            )
        assert ei.value.code == "BUDGET_EXHAUSTED"
        assert seen_in_tx == [(True, True, False)]
        assert db_core.connect().execute(
            "SELECT COUNT(*) FROM agent_assignments WHERE agent_id=?", (agent_id,)
        ).fetchone()[0] == 0
        assert db_core.connect().execute(
            "SELECT COUNT(*) FROM agent_runs WHERE agent_id=?", (agent_id,)
        ).fetchone()[0] == 0
        monkeypatch.setattr(agent_budget, "bind_in_tx", original_bind)

        # Pure-SELECT resolver succeeds while an independent dedicated writer holds BEGIN IMMEDIATE.
        asg_id, msg_id = _make_assignment("owner", a)
        scope = binding.capture_authenticated_scope()
        with db_core._make_connection(db_core.ClosingConnection) as writer:
            writer.execute("BEGIN IMMEDIATE")
            try:
                auth = adapter.resolve_authority(asg_id, msg_id)
                snap = adapter.pending_agent_results(scope)
                assert auth is not None and auth.active is True
                assert [i["assignment_id"] for i in snap["items"]] == [asg_id]
                assert writer.in_transaction is True
            finally:
                writer.rollback()
    finally:
        reset_context(t_a)


def test_concurrent_session_revocation_blocks_ack_inside_write_tx(world, monkeypatch):
    """Session archived before ACK acquires write lock must fail closed inside BEGIN IMMEDIATE."""
    from core.identity.workspace_context import set_context, reset_context
    from core.runtime import db_core
    from core.services import agent_result_inbox_adapter as adapter

    monkeypatch.setattr(db_core, "_POOL_DISABLED", False)
    _db, _db_inbox, _binding, a, _b, _state, _add = world
    t_a = set_context(workspace_name="owner", user_id="owner", session_id=a, role="owner")
    try:
        asg_id, msg_id = _make_assignment("owner", a, delivery_status="delivered")
    finally:
        reset_context(t_a)

    revoker_locked, release_revoker, ack_done = Event(), Event(), Event()

    def revoke_session():
        with db_core._make_connection(db_core.ClosingConnection) as w:
            w.execute("BEGIN IMMEDIATE")
            w.execute("UPDATE chat_sessions SET archived=1 WHERE session_id=?", (a,))
            revoker_locked.set()
            assert release_revoker.wait(3)
            w.commit()

    def attempt_ack():
        tok = set_context(workspace_name="owner", user_id="owner", session_id=a, role="owner")
        try:
            return adapter.acknowledge_agent_result(asg_id)
        finally:
            reset_context(tok)
            ack_done.set()

    with ThreadPoolExecutor(max_workers=1) as p1, ThreadPoolExecutor(max_workers=1) as p2:
        f_rev = p1.submit(revoke_session)
        try:
            assert revoker_locked.wait(3)
            f_ack = p2.submit(attempt_ack)
            assert ack_done.wait(0.15) is False
        finally:
            release_revoker.set()
        f_rev.result(timeout=3)
        res = f_ack.result(timeout=3)
    assert res["status"] == "error" and res["code"] == "INVALID_SCOPE"
    out = db_core.connect().execute(
        "SELECT delivery_status FROM agent_result_outbox WHERE message_id=?", (msg_id,)
    ).fetchone()
    fref = db_core.connect().execute(
        "SELECT acknowledged_at FROM agent_feed_refs WHERE ref_kind='agent' AND ref_id=?", (asg_id,)
    ).fetchone()
    assert out["delivery_status"] == "delivered"
    assert fref is None or fref["acknowledged_at"] == ""


def test_cross_owner_same_owner_ab_unknown_scope_and_no_foreign_leak(world, monkeypatch):
    from core.identity.workspace_context import set_context, reset_context
    from core.runtime import db_core
    from core.services import (agent_result_inbox_adapter as adapter, chat_sessions,
                               inbox_gate, agent_contract_projection as proj)
    from core.tools.inbox_tools import _exec_inbox_ack

    monkeypatch.setattr(db_core, "_POOL_DISABLED", False)
    _db, _db_inbox, binding, a, b, _state, _add = world
    a2 = chat_sessions.create_chat_session(
        kind="code", workspace_kind="container", workspace_root="/fixture/code-b",
    )["id"]
    t_o = set_context(workspace_name="other", user_id="other", role="member")
    try:
        c = chat_sessions.create_chat_session(
            kind="code", workspace_kind="container", workspace_root="/fixture/other",
        )["id"]
    finally:
        reset_context(t_o)

    # Unauthenticated assignment in session A lacks provenance and parks.
    asg_unbound, _ = _make_assignment("owner", a)
    t_a = set_context(workspace_name="owner", user_id="owner", session_id=a, role="owner")
    try:
        asg_bound, _ = _make_assignment("owner", a)
        asg_open, _ = _make_assignment("owner", a, terminal_status="", with_outbox=False)
        assert inbox_gate.evaluer_inbox_mutation("owner", "bash", {"command": "touch x"})["blokeret"] is True
        assert _exec_inbox_ack({"id": asg_bound, "owner_user_id": "owner"})["code"] == "INVALID_ARGUMENT"
    finally:
        reset_context(t_a)

    # Foreign & missing IDs must produce byte-identical unknown responses (no existence/provenance/status leak).
    for ctx_kw in (
        {"workspace_name": "owner", "user_id": "owner", "session_id": a2, "role": "owner"},
        {"workspace_name": "other", "user_id": "other", "session_id": c, "role": "member"},
    ):
        tok = set_context(**ctx_kw)
        try:
            assert inbox_gate.evaluer_inbox_mutation(ctx_kw["user_id"], "bash", {"command": "touch x"})["blokeret"] is False
            # Scope filter in SQL before park counts: session A's unbound row is NOT parked in A2 or C.
            snap = adapter.pending_agent_results(binding.capture_authenticated_scope())
            assert snap["items"] == [] and snap["parked"] == 0
            r_miss = _exec_inbox_ack({"id": "asg-nonexistent"})
            for target in (asg_bound, asg_unbound, asg_open):
                r_for = _exec_inbox_ack({"id": target})
                assert (r_for["status"], r_for["code"], r_for["error"]) == (
                    r_miss["status"], r_miss["code"], r_miss["error"],
                )
            assert proj.acknowledge("owner", asg_bound)["code"] == "INVALID_SCOPE"
        finally:
            reset_context(tok)

    # Chat session B and unknown scope never globally block and cannot ack.
    t_b = set_context(workspace_name="owner", user_id="owner", session_id=b, role="owner")
    try:
        assert inbox_gate.evaluer_inbox_mutation("owner", "bash", {"command": "touch x"})["blokeret"] is False
        assert _exec_inbox_ack({"id": asg_bound})["code"] == "INVALID_SCOPE"
    finally:
        reset_context(t_b)
    res_u = inbox_gate.evaluer_inbox_mutation("owner", "bash", {"command": "touch x"})
    assert res_u["blokeret"] is False and res_u.get("coverage") == "unknown"
    assert _exec_inbox_ack({"id": asg_bound})["code"] == "INVALID_SCOPE"


def test_terminal_only_claimed_not_ack_effects_and_recovery_controls(world, monkeypatch):
    from core.identity.workspace_context import set_context, reset_context
    from core.runtime import db_core, db_agent_contract as dac, db_agent_feed as feed
    from core.services import (agent_result_inbox_adapter as adapter,
                               agent_contract_projection as proj, inbox_gate)
    from core.tools.inbox_tools import _exec_inbox_ack

    monkeypatch.setattr(db_core, "_POOL_DISABLED", False)
    _db, db_inbox, _binding, a, _b, _state, _add = world
    t_a = set_context(workspace_name="owner", user_id="owner", session_id=a, role="owner")
    try:
        asg_open, _ = _make_assignment("owner", a, terminal_status="", with_outbox=False)
        assert _exec_inbox_ack({"id": asg_open})["code"] == "INVALID_TRANSITION"
        asg_no_out, _ = _make_assignment("owner", a, terminal_status="failed", with_outbox=False)
        assert _exec_inbox_ack({"id": asg_no_out})["code"] == "MISSING_RESULT_OUTBOX"

        asg_id, msg_id = _make_assignment("owner", a, terminal_status="completed", delivery_status="delivered")
        assert feed.mark_read(owner_user_id="owner", ref_kind="agent", ref_id=asg_id) is True
        assert inbox_gate.evaluer_inbox_mutation("owner", "bash", {"command": "touch x"})["blokeret"] is True
        dac.advance_delivery(message_id=msg_id, owner_user_id="owner", to_status="claimed_by_model_step")
        assert inbox_gate.evaluer_inbox_mutation("owner", "bash", {"command": "touch x"})["blokeret"] is True

        for tool, args in [
            ("bash", {"command": "touch /tmp/m4"}),
            ("bash_session_run", {"command": "touch /tmp/m4"}),
            ("operator_bash_session_run", {"command": "touch /tmp/m4"}),
            ("write_file", {"path": "x", "content": "y"}),
            ("unknown_custom_mutator_xyz", {}),
        ]:
            ev = inbox_gate.evaluer_inbox_mutation("owner", tool, args)
            assert ev["blokeret"] is True and "inbox_ack" in ev["varsel"]
            assert "POST /agents/contract" not in ev["varsel"]
            assert "Brug `inbox`" in ev["varsel"] and "`inbox_ack(id)`" in ev["varsel"]

        for tool, args in [
            ("inbox", {}),
            ("inbox_ack", {"id": asg_id}),
            ("inbox_done", {"id": "x"}),
            ("inbox_drop", {"id": "x", "reason": "r"}),
            ("bash_session_run", {"command": "git status"}),
        ]:
            assert inbox_gate.evaluer_inbox_mutation("owner", tool, args)["blokeret"] is False

        original_recovery = inbox_gate._flugtvej_findes
        monkeypatch.setattr(inbox_gate, "_flugtvej_findes", lambda: False)
        ev_miss = inbox_gate.evaluer_inbox_mutation("owner", "bash", {"command": "touch /tmp/m4"})
        assert ev_miss["blokeret"] is True and ev_miss["status"] == "missing_recovery_tool"
        monkeypatch.setattr(inbox_gate, "_flugtvej_findes", original_recovery)

        assert inbox_gate.haandter_inbox_gate_fejl("bash_session_run", {"command": "touch x"}, RuntimeError("db"))["status"] == "mandatory_gate_error"
        assert inbox_gate.haandter_inbox_gate_fejl("inbox_ack", {"id": asg_id}, RuntimeError("db"))["blokeret"] is False

        with db_inbox.connect() as conn:
            db_inbox._ensure_skema(conn)
            before_rows = conn.execute("SELECT COUNT(*) FROM inbox_items").fetchone()[0]
        assert _exec_inbox_ack({"id": asg_id})["status"] == "ok"
        with db_inbox.connect() as conn:
            after_rows = conn.execute("SELECT COUNT(*) FROM inbox_items").fetchone()[0]
        assert after_rows == before_rows
        assert inbox_gate.evaluer_inbox_mutation("owner", "bash", {"command": "touch x"})["blokeret"] is False

        asg2, msg2 = _make_assignment("owner", a, delivery_status="delivered")
        assert proj.acknowledge("owner", asg2)["status"] == "ok"
        assert adapter.resolve_authority(asg2, msg2).active is False
    finally:
        reset_context(t_a)


def test_ack_matcher_raa_owner_raekke_mod_kanonisk_scope(world, monkeypatch):
    """Legacy-raekker med raa owner_user_id (discord-id) kan kvitteres med kanonisk scope."""
    from core.identity.workspace_context import set_context, reset_context
    from core.runtime import db_core
    from core.services import agent_result_inbox_adapter as adapter, inbox_binding

    _db, _db_inbox, _binding, a, _b, _state, _add = world
    raw = "1246415163603816499"
    real = inbox_binding.canonical_owner
    monkeypatch.setattr(inbox_binding, "canonical_owner",
                        lambda v: "owner" if str(v) == raw else real(v))
    tok = set_context(workspace_name="owner", user_id="owner", session_id=a, role="owner")
    try:
        asg_id, msg_id = _make_assignment("owner", a)
        conn = db_core.connect()
        conn.execute("UPDATE agent_assignments SET owner_user_id=? WHERE assignment_id=?", (raw, asg_id))
        conn.execute("UPDATE agent_result_outbox SET owner_user_id=? WHERE assignment_id=?", (raw, asg_id))
        conn.commit()
        r = adapter.acknowledge_agent_result(asg_id)
        assert r["status"] == "ok" and r["acknowledged"] is True, r
        out = db_core.connect().execute(
            "SELECT delivery_status FROM agent_result_outbox WHERE message_id=?", (msg_id,)).fetchone()
        fref = db_core.connect().execute(
            "SELECT acknowledged_at FROM agent_feed_refs WHERE ref_kind='agent' AND ref_id=?",
            (asg_id,)).fetchone()
        assert out["delivery_status"] == "acknowledged"
        assert fref["acknowledged_at"]
    finally:
        reset_context(tok)


def test_inbox_ack_og_inbox_ignorerer_runtime_selectors(monkeypatch):
    from core.tools import inbox_tools

    seen = {}
    import core.services.agent_result_inbox_adapter as adapter
    monkeypatch.setattr(adapter, "acknowledge_agent_result",
                        lambda asg_id, **kw: seen.setdefault("id", asg_id) and
                        {"status": "ok", "message_id": "m"})
    rt = {"_runtime_session_id": "s", "_runtime_trust_all": True, "_runtime_owner": "o",
          "_runtime_workspace": "w", "_runtime_turn_id": "t"}
    r = inbox_tools._exec_inbox_ack({"id": "asg-1", **rt})
    assert r["status"] == "ok" and seen["id"] == "asg-1"
    # reelt ukendt parameter afvises stadig
    bad = inbox_tools._exec_inbox_ack({"id": "asg-1", "foo": 1, **rt})
    assert bad["code"] == "INVALID_ARGUMENT" and "foo" in bad["error"] and "_runtime" not in bad["error"]
    # inbox: selectors fjernes foer validering
    from core.services import inbox_query
    assert inbox_query._validate_selectors(inbox_tools._strip_runtime({"view": "overview", **rt}))[1] is None


def test_dispatch_med_raa_discord_owner_faar_kildebinding(world, monkeypatch):
    """Målt 21/12-2026: chat-dispatch med rå discord-id som owner gav tom
    source_binding_json → inbox_ack svarede MISSING_PROVENANCE.

    capture_assignment_creation_context sammenlignede den rå owner med den
    kanoniske scope-owner og returnerede None. Nu bruges _canon, så dispatch
    fra en chat-session får en verificerbar binding og inbox_ack virker.
    """
    from core.identity.workspace_context import set_context, reset_context
    from core.runtime import db_agent_contract as dac
    from core.services import agent_result_inbox_adapter as adapter, inbox_binding

    _db, _db_inbox, _binding, a, _b, _state, _add = world
    raw = "1246415163603816499"
    real = inbox_binding.canonical_owner
    monkeypatch.setattr(inbox_binding, "canonical_owner",
                        lambda v: "owner" if str(v) == raw else real(v))
    tok = set_context(workspace_name="owner", user_id="owner", session_id=a, role="owner")
    try:
        agent_id = f"agt-{uuid.uuid4().hex[:8]}"
        _seed_agent(dac._conn(), agent_id, raw, a)
        acc = dac.accept_assignment(agent_id=agent_id, owner_user_id=raw,
                                    origin_session_id=a, goal="verify binding")
        row = dac._conn().execute(
            "SELECT source_binding_json FROM agent_assignments WHERE assignment_id=?",
            (acc["assignment_id"],)).fetchone()
        assert str(row["source_binding_json"] or "").strip(), "kildebindingen blev tom"
        dac.commit_terminal_outcome(assignment_id=acc["assignment_id"],
                                    status="completed", summary="s")
        r = adapter.acknowledge_agent_result(acc["assignment_id"])
        assert r["status"] == "ok" and r["acknowledged"] is True, r
    finally:
        reset_context(tok)


def test_pending_agent_results_slaar_ejeren_op_en_gang_pr_forskellig_raa_ejer_ikke_pr_raekke(world, monkeypatch):
    """24/12-2026: gaten kaldte canonical_owner ca. 2.000 gange pr. kald (SQL-funktionen kører for HVER række i agent_assignments, også de
    der ikke er scopets). Huskes nu pr. rå ejer inden for ET kald; resultatet er uændret, og et nyt kald slår frisk op igen."""
    from core.identity.workspace_context import set_context, reset_context
    from core.services import agent_result_inbox_adapter as adapter

    _db, _db_inbox, binding, a, b, _state, _add = world
    t_a = set_context(workspace_name="owner", user_id="owner", session_id=a, role="owner")
    try:
        mine = [_make_assignment("owner", a)[0] for _ in range(3)]
        for _ in range(30):                                   # rækker i en ANDEN session: SQL-funktionen kører også for dem
            _make_assignment("owner", b)
        scope = binding.capture_authenticated_scope()
        kald: list[str] = []
        ægte = binding.canonical_owner
        monkeypatch.setattr(binding, "canonical_owner", lambda raa: (kald.append(str(raa)), ægte(raa))[1])

        snap = adapter.pending_agent_results(scope)
        assert sorted(i["assignment_id"] for i in snap["items"]) == sorted(mine)             # samme resultat som før
        første = len(kald)
        assert første <= 3 * 6 + 3, f"{første} opslag for 33 rækker (3 fundne): SQL-funktionen skal huske pr. rå ejer"
        pending_agent_results_igen = adapter.pending_agent_results(scope)
        assert len(kald) - første >= 1 and len(pending_agent_results_igen["items"]) == 3      # frisk opslag ved hvert nyt kald
    finally:
        reset_context(t_a)


def test_ejer_huskedictionen_er_lokal_for_ET_kald_ikke_modul_eller_global():
    """Autorisation maa ikke bygge paa en cache paa tvaers af kald (jf. inbox_identity): `_husk` skal vaere et dict-literal INDE i
    pending_agent_results, ikke en global/default-argument/modulvariabel."""
    import ast
    import core.services.agent_result_inbox_adapter as m
    traer = ast.parse(open(m.__file__, encoding="utf-8").read())
    fn = next(n for n in ast.walk(traer) if isinstance(n, ast.FunctionDef) and n.name == "pending_agent_results")
    tildelinger = [n for n in ast.walk(fn) if isinstance(n, (ast.Assign, ast.AnnAssign))
                   and any(getattr(t, "id", "") == "_husk" for t in (n.targets if isinstance(n, ast.Assign) else [n.target]))]
    assert len(tildelinger) == 1 and isinstance(tildelinger[0].value, ast.Dict) and not tildelinger[0].value.keys
    modul_niveau = [n for n in traer.body if isinstance(n, (ast.Assign, ast.AnnAssign))
                    and any(getattr(t, "id", "") == "_husk" for t in (n.targets if isinstance(n, ast.Assign) else [n.target]))]
    assert modul_niveau == []
