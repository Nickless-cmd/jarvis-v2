"""Loss of an acceptance ACK is distinct from an interrupted model run."""
from datetime import UTC, datetime, timedelta
import sqlite3

import pytest

from tests.inbox_admission_support import world
from tests.test_self_wakeup_m2_decisions_and_prompt import sw_world, _inbox_row, _set_wakeup_times
from core.runtime import db_inbox_admission as adm, db_inbox_source_lifecycle as life
from core.services import inbox_prestart_recovery as recovery, self_wakeup as wake


@pytest.mark.parametrize("fault", ["recover", "crash", "visible", "receipt", "unknown", "expired"])
def test_failed_prestart(sw_world, monkeypatch, fault):
    from core.identity.workspace_context import reset_context, set_context

    _, db, _, sid, *_ = sw_world
    ctx = set_context(workspace_name="owner", user_id="owner", role="owner", session_id=sid)
    try:
        wid = wake.schedule_self_wakeup(delay_seconds=60, prompt="sample wake")["wakeup"]["wakeup_id"]
        _set_wakeup_times(db, "owner", wid, fire_at=datetime.now(UTC) - timedelta(seconds=10))
        claim = adm.claim_item(_inbox_row(db, "owner", wid))["claim"]
        run = "autonomous-no-start"
        assert adm.start_claim(claim)
        assert adm.prepare_accept_claim(claim, run_id=run, session_id=sid)
        def lost(*args):
            raise sqlite3.OperationalError("database is locked")
        with monkeypatch.context() as m:
            m.setattr(life, "_ack", lost)
            assert not life.deliver(claim, run_id=run, event="accepted")
        if fault != "unknown":
            assert adm.park_prestart_claim(claim, run_id=run)
        if fault == "visible":
            with db.connect() as conn:
                conn.execute("INSERT INTO visible_runs(run_id,session_id,lane,provider,model,status,finished_at) "
                             "VALUES (?,?,'visible','test','test','completed','2026-01-01')", (run, sid))
        if fault == "receipt":
            records = wake._load()
            next(r for r in records if r['wakeup_id'] == wid)['m1_accepted']['claim_epoch'] += 1
            wake._save(records)
        if fault == "expired":
            _set_wakeup_times(db, "owner", wid, fire_at=datetime.now(UTC) - timedelta(hours=2),
                              expires_at=datetime.now(UTC) - timedelta(hours=1))
        if fault == "crash":
            save = recovery.state_store.save_json_private
            def interrupted(*args):
                save(*args)
                raise OSError("after source commit")
            with monkeypatch.context() as m:
                m.setattr(recovery.state_store, "save_json_private", interrupted)
                recovery.recover("owner")
                assert _inbox_row(db, "owner", wid)["admission_state"] == "needs_reconcile"
        recovery.recover("owner")
        recovery.recover("owner")
        after = _inbox_row(db, "owner", wid)
        assert after["status"] == "aaben"
        if fault not in {"recover", "crash"}:
            assert after["claim_token"] == claim["claim_token"]
            assert after["admitted_run_id"] == run
            return
        assert after["admission_state"] == "bound"
        assert not life.deliver(claim, run_id=run, event="accepted")
        new = adm.claim_item(after)["claim"]
        assert new["claim_epoch"] == claim["claim_epoch"] + 1
        assert adm.claim_item(after)["status"] == "denied"
        assert adm.start_claim(new)
        assert adm.prepare_accept_claim(new, run_id="new", session_id=sid)
        assert life.deliver(new, run_id="new", event="accepted")
        assert adm.confirm_accept_claim(new, run_id="new")
        rec = next(r for r in wake._load() if r["wakeup_id"] == wid)
        assert rec["m1_rejected_prestart"]["run_id"] == run
        assert rec["m1_accepted"]["run_id"] == "new"
    finally:
        reset_context(ctx)


def test_confirmed_interruption_fences_only_that_wake(sw_world):
    from core.identity.workspace_context import reset_context, set_context
    from core.services import inbox_state

    _, db, _, sid, *_ = sw_world
    ctx = set_context(workspace_name="owner", user_id="owner", role="owner", session_id=sid)
    try:
        def book(prompt):
            wid = wake.schedule_self_wakeup(delay_seconds=60, prompt=prompt)["wakeup"]["wakeup_id"]
            _set_wakeup_times(db, "owner", wid, fire_at=datetime.now(UTC) - timedelta(seconds=10))
            return _inbox_row(db, "owner", wid)
        first, second = book("first wake"), book("second wake")
        claim = adm.claim_item(first)["claim"]
        run = "autonomous-interrupted"
        assert adm.start_claim(claim)
        assert adm.prepare_accept_claim(claim, run_id=run, session_id=sid)
        assert life.deliver(claim, run_id=run, event="accepted")
        assert adm.confirm_accept_claim(claim, run_id=run)
        with db.connect() as conn:
            conn.execute("INSERT INTO visible_runs(run_id,user_id,session_id,lane,provider,model,status,finished_at) "
                         "VALUES (?,'other',?,'visible','test','test','interrupted','now')", (run, sid))
        assert inbox_state.afregn_terminale_claims("owner")["afregnet"] == 0
        assert adm.claim_item(second)["reason"] == "session_claimed"
        assert _inbox_row(db, "owner", first["binding"]["source_id"])["admission_state"] == "accepted"
        with db.connect() as conn:
            conn.execute("UPDATE visible_runs SET user_id='owner' WHERE run_id=?", (run,))
        assert inbox_state.afregn_terminale_claims("owner")["afregnet"] == 0
        assert adm.claim_item(second)["status"] == "ok"
        old = _inbox_row(db, "owner", first["binding"]["source_id"])
        assert old["status"] == "aaben" and old["admission_state"] == "needs_reconcile"
        assert adm.claim_item(old)["status"] == "denied"
    finally:
        reset_context(ctx)
