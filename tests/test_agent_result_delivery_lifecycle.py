"""Wakeup-levering: pending -> in_flight -> processed. De seks tilfælde."""
from __future__ import annotations

import pytest

from tests.test_agent_result_inbox import k  # noqa: F401  (fixture)

O, S = "bjorn", "s1"
GAMMEL = "2000-01-01T00:00:00+00:00"


def _row(c):
    (m,) = c._conn().execute("SELECT * FROM agent_result_outbox").fetchall()
    return dict(m)


def _claim(run_id):
    from core.services.agent_result_inbox import claim_for_model_step

    return claim_for_model_step(owner_user_id=O, session_id=S, run_id=run_id)


def _settle(run_id, status):
    from core.services.agent_result_inbox import settle_run_claims

    settle_run_claims(run_id=run_id, run_status=status)


def _ael(c, *, lease=GAMMEL):
    conn = c._conn()
    conn.execute("UPDATE agent_result_outbox SET updated_at=?, lease_expires_at=?", (GAMMEL, lease))
    conn.commit()


def test_claim_records_run_token_and_lease(k):
    k.settle("a1")
    assert _claim("run-1")
    m = _row(k)
    assert (m["delivery_status"], m["claimed_by_run_id"]) == ("claimed_by_model_step", "run-1")
    assert m["claim_token"] and m["lease_expires_at"] > m["updated_at"]
    assert m["processed_checkpoint_id"] == ""


def test_crash_expired_lease_returns_result_to_pending(k):
    k.settle("a1")
    _claim("run-1")
    assert k.release_stale_claims()["released"] == 0       # levende lease røres ikke
    _ael(k)
    assert k.release_stale_claims()["released"] == 1
    m = _row(k)
    assert (m["delivery_status"], m["claim_token"], m["claimed_by_run_id"]) == ("accepted", "", "")
    assert "agent_id=a1" in _claim("run-2")


@pytest.mark.parametrize("status", ["failed", "interrupted", "failed_terminal"])
def test_retry_unsuccessful_run_releases_and_next_run_gets_it_once(k, status):
    k.settle("a1")
    msg = _claim("run-1") and _row(k)["message_id"]
    _settle("run-1", status)
    assert _row(k)["delivery_status"] == "accepted"
    assert "agent_id=a1" in _claim("run-2")
    assert _row(k)["message_id"] == msg                    # message_id er permanent delivery_id
    _settle("run-2", "completed")
    assert _row(k)["delivery_status"] == "processed"
    assert _claim("run-3") == ""


def test_concurrency_stale_holder_cannot_commit_a_reclaimed_result(k):
    k.settle("a1")
    (first,) = k.claim_pending_results(owner_user_id=O, origin_session_id=S, claiming_run_id="run-1")
    assert k.claim_pending_results(owner_user_id=O, origin_session_id=S, claiming_run_id="run-2") == []
    _ael(k)
    k.release_stale_claims()
    (second,) = k.claim_pending_results(owner_user_id=O, origin_session_id=S, claiming_run_id="run-2")
    assert first["claim_token"] != second["claim_token"]
    assert k.commit_processed(claim_token=first["claim_token"], checkpoint_id="cp-1") == 0
    _settle("run-1", "cancelled")                          # må ikke frigive run-2's claim
    assert _row(k)["claimed_by_run_id"] == "run-2"
    assert k.commit_processed(claim_token=second["claim_token"], checkpoint_id="cp-2") == 1
    assert _row(k)["processed_checkpoint_id"] == "cp-2"


def test_a_living_run_renews_its_lease_each_round(k):
    k.settle("a1")
    _claim("run-1")
    _ael(k)
    _claim("run-1")                                        # næste runde
    assert k.release_stale_claims()["released"] == 0
    assert _row(k)["delivery_status"] == "claimed_by_model_step"


def test_cancellation_releases_without_acknowledging(k):
    k.settle("a1")
    _claim("run-1")
    _settle("run-1", "cancelled")
    m = _row(k)
    assert (m["delivery_status"], m["processed_checkpoint_id"]) == ("accepted", "")


def test_restart_recovers_legacy_claim_without_lease_and_keeps_fresh_one(k):
    k.settle("a1")
    _claim("")
    conn = k._conn()
    conn.execute("UPDATE agent_result_outbox SET lease_expires_at=''")
    conn.commit()
    assert k.release_stale_claims()["released"] == 0       # nyclaimet før kolonnen fandtes
    _ael(k, lease="")
    assert k.release_stale_claims()["released"] == 1


def test_already_handled_retention_round_never_resets_processed(k, monkeypatch):
    from core.services import agent_retention, agent_worktrees

    k.settle("a1")
    _claim("run-1")
    _settle("run-1", "completed")
    assert _row(k)["processed_checkpoint_id"] == "run-completed:run-1"
    _ael(k)                                                # gammel på begge ure
    monkeypatch.setattr(agent_retention, "_last_run", 0.0)
    monkeypatch.setattr(agent_retention, "run", lambda: {})
    monkeypatch.setattr(agent_worktrees, "sweep", lambda: {})
    assert agent_retention.run_if_due()["stale_claims"]["released"] == 0
    assert _row(k)["delivery_status"] == "processed"
    _settle("run-1", "failed")
    mid = _row(k)["message_id"]
    assert k.advance_delivery(message_id=mid, owner_user_id=O,
                              to_status="claimed_by_model_step")["delivery_status"] == "processed"
    assert _claim("run-2") == ""


def test_the_visible_run_passes_its_run_id_and_settles_in_finally():
    import ast
    import inspect
    import textwrap

    from core.services import visible_runs

    tree = ast.parse(textwrap.dedent(inspect.getsource(visible_runs._stream_visible_run)))
    calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call)]
    (claim,) = [c for c in calls if getattr(c.func, "id", "") == "_ar_til_hale"]
    assert "run_id" in {kw.arg for kw in claim.keywords}
    finals = [s for t in ast.walk(tree) if isinstance(t, ast.Try) for s in t.finalbody]
    assert any(getattr(n.func, "id", "") == "settle_run_claims"
               for s in finals for n in ast.walk(s) if isinstance(n, ast.Call))


def test_advance_delivery_rejects_processed_without_checkpoint(k):
    k.settle("a1")
    mid = _row(k)["message_id"]
    with pytest.raises(k.ContractError, match="processed"):
        k.advance_delivery(message_id=mid, owner_user_id=O, to_status="processed")
    assert _row(k)["delivery_status"] == "accepted"
    _claim("run-1")
    with pytest.raises(k.ContractError, match="processed"):
        k.advance_delivery(message_id=mid, owner_user_id=O, to_status="processed")
    assert _row(k)["delivery_status"] == "claimed_by_model_step"
    assert k.commit_processed(claim_token=_row(k)["claim_token"], checkpoint_id="cp") == 1
    assert _row(k)["processed_checkpoint_id"] == "cp"


def test_render_failure_releases_only_new_claims_before_settlement(k, monkeypatch):
    from core.services import agent_result_inbox as inbox

    k.settle("a1")
    assert "agent_id=a1" in _claim("run-1")
    k.settle("a2")

    def fail_render(*args, **kwargs):
        raise ValueError("render failed")

    with monkeypatch.context() as patch:
        patch.setattr(inbox, "_render", fail_render)
        assert _claim("run-1") == ""

    _settle("run-1", "completed")
    states = {m["sender_agent_id"]: m["delivery_status"] for m in
              k._conn().execute("SELECT sender_agent_id, delivery_status FROM agent_result_outbox")}
    assert states == {"a1": "processed", "a2": "accepted"}
    assert "agent_id=a2" in _claim("run-2")
    assert _claim("run-3") == ""
