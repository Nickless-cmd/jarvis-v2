from core.runtime.db import connect, init_db


def test_costs_table_has_user_id_column():
    # init_db() runs the additive schema migration (CREATE/ALTER-if-missing,
    # idempotent) against the real runtime DB, same pattern as
    # tests/test_credit_assignment.py. The additive column must be present.
    init_db()
    with connect() as conn:
        cols = {row[1] for row in conn.execute("PRAGMA table_info(costs)")}
    assert "user_id" in cols


import core.costing.ledger as ledger


class _FakeConn:
    def __init__(self, sink):
        self.sink = sink
    def execute(self, sql, params=None):
        if params is not None:
            self.sink["sql"] = " ".join(sql.split())
            self.sink["params"] = params
        return self
    def commit(self):
        self.sink["committed"] = True
    def __enter__(self):
        return self
    def __exit__(self, *a):
        return False


def test_record_cost_writes_user_id(monkeypatch):
    sink = {}
    monkeypatch.setattr(ledger, "connect", lambda: _FakeConn(sink))
    # keep the egress side-effect from firing during the test
    import core.services.central_llm_egress as egress
    monkeypatch.setattr(egress, "observe", lambda **k: None)
    ledger.record_cost(lane="agent", provider="deepseek", model="deepseek-v4-flash",
                       input_tokens=10, output_tokens=5, cost_usd=0.001, user_id="member_x")
    assert "user_id" in sink["sql"]
    assert "member_x" in sink["params"]


def test_record_cost_user_id_defaults_empty(monkeypatch):
    sink = {}
    monkeypatch.setattr(ledger, "connect", lambda: _FakeConn(sink))
    import core.services.central_llm_egress as egress
    monkeypatch.setattr(egress, "observe", lambda **k: None)
    ledger.record_cost(lane="agent", provider="deepseek", model="deepseek-v4-flash",
                       input_tokens=1, output_tokens=1, cost_usd=0.0)
    # additive default: no user_id passed -> '' written, old call sites unaffected
    assert sink["params"][-2] == ""  # user_id is second-to-last (before created_at)


def _bind_isolated_connection(monkeypatch):
    """Bind ledger's module-level import to isolated_runtime's reloaded DB."""
    from core.runtime.db import connect as isolated_connect

    monkeypatch.setattr(ledger, "connect", isolated_connect)
    return isolated_connect


def test_record_cost_resolves_empty_user_id_from_visible_run(
    isolated_runtime, monkeypatch
):
    isolated_connect = _bind_isolated_connection(monkeypatch)
    with isolated_connect() as conn:
        conn.execute(
            """
            INSERT INTO visible_runs (
                run_id, lane, provider, model, status, finished_at, user_id
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "visible-user-cost",
                "visible",
                "openai",
                "gpt-test",
                "done",
                "2026-11-29T00:00:00+00:00",
                "mikkel",
            ),
        )

    ledger.record_cost(
        lane="visible",
        provider="openai",
        model="gpt-test",
        cost_usd=0.001,
        run_id="visible-user-cost",
    )

    with isolated_connect() as conn:
        row = conn.execute(
            "SELECT user_id FROM costs WHERE run_id = ?", ("visible-user-cost",)
        ).fetchone()
    assert row["user_id"] == "mikkel"


def test_record_cost_keeps_empty_user_id_for_unknown_run(
    isolated_runtime, monkeypatch
):
    isolated_connect = _bind_isolated_connection(monkeypatch)

    ledger.record_cost(
        lane="agent",
        provider="openai",
        model="gpt-test",
        cost_usd=0.001,
        run_id="unknown-run",
    )

    with isolated_connect() as conn:
        row = conn.execute(
            "SELECT user_id FROM costs WHERE run_id = ?", ("unknown-run",)
        ).fetchone()
    assert row["user_id"] == ""


def test_record_cost_resolves_delegated_owner_from_agent_run(
    isolated_runtime, monkeypatch
):
    isolated_connect = _bind_isolated_connection(monkeypatch)
    with isolated_connect() as conn:
        from core.runtime.db_agent_contract import ensure_agent_contract_tables

        ensure_agent_contract_tables(conn)
        conn.execute(
            """
            INSERT INTO agent_runs (
                run_id, agent_id, status, owner_user_id, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                "run-delegated-cost",
                "agent-delegated",
                "completed",
                "delegating-owner",
                "2026-11-29T00:00:00+00:00",
                "2026-11-29T00:00:00+00:00",
            ),
        )

    ledger.record_cost(
        lane="agent",
        provider="openai",
        model="gpt-test",
        cost_usd=0.001,
        run_id="run-delegated-cost",
    )

    with isolated_connect() as conn:
        row = conn.execute(
            "SELECT user_id FROM costs WHERE run_id = ?", ("run-delegated-cost",)
        ).fetchone()
    assert row["user_id"] == "delegating-owner"
