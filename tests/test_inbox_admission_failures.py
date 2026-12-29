"""Real SQLite claim state; model/thread transport is never executed."""
from types import SimpleNamespace
import pytest
from tests.inbox_admission_support import world, register


def claim_for(world):
    from core.runtime import db_inbox_admission as claims
    return claims.claim_item(register(world, world[-1]())['post'])['claim']


def row_for(world, claim):
    return world[1].hent(bruger_id='owner', kilde_id=claim['kilde_id'])


@pytest.mark.parametrize('fault', ['false', 'exception', 'ack_failure', 'confirmation_failure', 'confirmation_response_lost'])
def test_actual_prestart_failure_parks_without_thread_or_replay(world, monkeypatch, fault):
    import threading
    from core.runtime import db_inbox_admission as claims, db_inbox_source_lifecycle as life
    from core.services import inbox_idle_waker as w, visible_runs as vr, inbox_source_adapters as adapters
    claim = claim_for(world)
    monkeypatch.setattr('core.services.background_start_reservation._active_reason', lambda _: '')
    monkeypatch.setattr('core.services.run_guard.blokeringsgrund', lambda *a: '')
    monkeypatch.setattr(vr, 'load_settings', lambda: SimpleNamespace(
        primary_model_lane='visible', visible_model_provider='p', visible_model_name='m',
        autonomous_model_provider='ap', autonomous_model_name='am'))
    monkeypatch.setattr(threading.Thread, 'start', lambda *_: pytest.fail('thread started'))
    calls = []
    def effect(post, event):
        calls.append((post['admission_state'], event))
        if fault == 'exception':
            raise OSError('synthetic source storage failure')
        return fault != 'false'
    monkeypatch.setattr(adapters, 'source_event', effect)
    if fault == 'ack_failure':
        monkeypatch.setattr(life, '_ack', lambda *_: (_ for _ in ()).throw(OSError('synthetic ack failure')))
    if fault == 'confirmation_response_lost':
        confirm = claims.confirm_accept_claim
        def lost_response(*a, **k):
            assert confirm(*a, **k)
            raise OSError('synthetic response lost after commit')
        monkeypatch.setattr(claims, 'confirm_accept_claim', lost_response)
    if fault == 'confirmation_failure':
        monkeypatch.setattr(claims, 'confirm_accept_claim', lambda *a, **k: (_ for _ in ()).throw(OSError('synthetic confirmation failure')))
    assert w._start_run('ignored', session_id=claim['session_id'], user_id='owner',
                        kilde_id=claim['kilde_id'], admission_claim=claim) is False
    row = row_for(world, claim)
    assert row['admission_state'] == 'needs_reconcile'
    assert row['admission_reason'] == 'prestart_source_rejected'
    assert row['admitted_run_id'].startswith('autonomous-')  # allocated identity, never started
    assert row['source_callback_error'].startswith('accepted:')
    assert calls == [('accepting', 'accepted')]
    life.reconcile('owner')
    assert len(calls) == 1
    assert not claims.release_claim(claim, start_rejected=True)
    assert claims.claim_item(row)['status'] == 'denied'
    assert not claims.settle_claim(claim, run_id=row['admitted_run_id'], outcome='completed')


def test_crash_in_prestart_phase_stays_fenced_without_replaying_source(world, monkeypatch):
    from core.runtime import db_inbox_admission as claims, db_inbox_source_lifecycle as life
    from core.services import inbox_source_adapters as adapters
    claim = claim_for(world)
    assert claims.start_claim(claim)
    assert claims.prepare_accept_claim(claim, run_id='allocated', session_id=claim['session_id'])
    row = row_for(world, claim)
    assert row['admission_state'] == 'accepting'
    assert row['admission_reason'] == 'prestart_incomplete'
    monkeypatch.setattr(adapters, 'source_event', lambda *_: pytest.fail('replayed incomplete start'))
    life.reconcile('owner')
    assert claims.claim_item(row)['status'] == 'denied'
    assert not claims.release_claim(claim, start_rejected=True)
    other = register(world, world[-1](occurrence='other'))['post']
    assert claims.claim_item(other)['reason'] == 'session_claimed'
    assert not claims.confirm_accept_claim(claim, run_id='allocated')  # missing source ACK


@pytest.mark.parametrize(('outcome', 'status'), [('completed', 'done'), ('failed', 'fejlet'),
                                                ('cancelled', 'drop'), ('done', 'done'), ('error', 'fejlet')])
def test_definite_terminal_outcomes_are_settled(world, outcome, status):
    from core.runtime import db_inbox_admission as claims
    claim = claim_for(world)
    assert claims.start_claim(claim)
    assert claims.accept_claim(claim, run_id='run', session_id=claim['session_id'])
    assert claims.settle_claim(claim, run_id='run', outcome=outcome)
    row = row_for(world, claim)
    assert (row['admission_state'], row['status']) == ('terminal', status)
    assert row['afgjort_grund'] == {'done': 'completed', 'error': 'failed'}.get(outcome, outcome)
    assert not claims.settle_claim(claim, run_id='run', outcome='completed')


@pytest.mark.parametrize('outcome', ['interrupted', 'unrecognized', 'paused'])
def test_ambiguous_outcomes_park_without_terminal_effect_or_retry(world, monkeypatch, outcome):
    from core.runtime import db_inbox_admission as claims, db_inbox_source_lifecycle as life
    from core.services import inbox_source_adapters as adapters
    claim = claim_for(world)
    assert claims.start_claim(claim)
    assert claims.accept_claim(claim, run_id='run', session_id=claim['session_id'])
    assert not claims.settle_claim(claim, run_id='other', outcome=outcome)
    assert row_for(world, claim)['admission_state'] == 'accepted'
    assert not claims.settle_claim(claim, run_id='run', outcome=outcome)
    row = row_for(world, claim)
    assert row['admission_state'] == 'needs_reconcile' and row['status'] == 'aaben'
    assert row['source_callback_error'].startswith('terminal:')
    monkeypatch.setattr(adapters, 'source_event', lambda *_: pytest.fail('terminal source effect'))
    life.reconcile('owner')
    assert not life.deliver(claim, run_id='run', event='terminal')
    assert claims.claim_item(row)['status'] == 'denied'


def test_waker_uses_exact_persisted_cancelled_not_wrapper_completed(world, monkeypatch):
    from core.runtime import db_inbox_admission as claims, db_visible
    from core.services import inbox_idle_waker as w, visible_runs as vr
    claim = claim_for(world)
    monkeypatch.setattr('core.services.background_start_reservation._active_reason', lambda _: '')
    monkeypatch.setattr(vr, 'get_last_visible_run_outcome', lambda: {'run_id': 'unrelated', 'status': 'completed'})
    def starter(text, **kw):
        assert kw['required_admission'](visible_run_id='cancelled-run', session_id=claim['session_id'])
        with world[0].connect() as conn:
            db_visible.ensure_visible_tables(conn)
            conn.execute("INSERT INTO visible_runs(run_id,lane,provider,model,status,finished_at,user_id) "
                         "VALUES ('cancelled-run','visible','fixture','fixture','cancelled','now','owner')")
        kw['completion_callback'](visible_run_id='cancelled-run', outcome='completed')
        return True
    monkeypatch.setattr('core.services.visible_autonomous_run.start_autonomous_run', starter)
    assert w._start_run('ignored', session_id=claim['session_id'], user_id='owner',
                        kilde_id=claim['kilde_id'], admission_claim=claim)
    row = row_for(world, claim)
    assert row['admission_state'] == 'terminal' and row['afgjort_grund'] == 'cancelled'
    assert row['status'] == 'drop'


def test_late_source_ack_cannot_ack_a_parked_prestart(world):
    from core.runtime import db_inbox_admission as claims, db_inbox_source_lifecycle as life
    claim = claim_for(world)
    assert claims.start_claim(claim)
    assert claims.prepare_accept_claim(claim, run_id='allocated', session_id=claim['session_id'])
    pending = row_for(world, claim)
    assert not claims.park_prestart_claim({**claim, 'claim_epoch': 0}, run_id='allocated')
    assert not claims.park_prestart_claim(claim, run_id='wrong-run')
    assert claims.park_prestart_claim(claim, run_id='allocated')
    assert not life._ack(pending, 'accepted')
    assert not claims.confirm_accept_claim(claim, run_id='allocated')
    row = row_for(world, claim)
    assert row['admission_state'] == 'needs_reconcile'
    assert row['source_accepted_ack'] == 0


def test_nonroutine_task_id_never_rebinds_routine_observability(world, monkeypatch):
    from core.runtime import db_inbox_admission as claims, db_routines
    from core.services import inbox_idle_waker as w
    post = register(world, world[-1](), task_id='unrelated-routine-run')['post']
    claim = claims.claim_item(post)['claim']
    seen = []
    monkeypatch.setattr(db_routines, 'bind_visible_run', lambda *a, **k: seen.append((a, k)))
    monkeypatch.setattr('core.services.background_start_reservation._active_reason', lambda _: '')
    def starter(text, **kw):
        assert kw['required_admission'](visible_run_id='source-run', session_id=claim['session_id'])
        kw['started_callback'](visible_run_id='source-run', session_id=claim['session_id'])
        return True
    monkeypatch.setattr('core.services.visible_autonomous_run.start_autonomous_run', starter)
    assert w._start_run('ignored', session_id=claim['session_id'], user_id='owner',
                        task_id=post['task_id'], kilde_id=claim['kilde_id'], admission_claim=claim)
    assert row_for(world, claim)['admitted_run_id'] == 'source-run'
    assert seen == []


def test_wrapper_completed_without_exact_outcome_is_unknown(world, monkeypatch):
    from core.runtime import db_visible
    from core.services import inbox_idle_waker as w, visible_runs as vr
    with world[0].connect() as conn:
        db_visible.ensure_visible_tables(conn)
    monkeypatch.setattr(vr, 'get_last_visible_run_outcome', lambda: {'run_id': 'other', 'status': 'completed'})
    assert w._exact_terminal_outcome('missing', 'completed') == 'outcome_missing'
    assert w._exact_terminal_outcome('missing', 'failed') == 'failed'


def test_callback_before_durable_terminal_waits_for_exact_run(world, monkeypatch):
    from core.runtime import db_visible
    from core.services import inbox_idle_waker as w, inbox_state

    claim = claim_for(world)
    monkeypatch.setattr('core.services.background_start_reservation._active_reason', lambda _: '')

    def starter(text, **kw):
        assert kw['required_admission'](visible_run_id='slow-outcome', session_id=claim['session_id'])
        with world[0].connect() as conn:
            db_visible.ensure_visible_tables(conn)
            conn.execute("INSERT INTO visible_runs(run_id,lane,provider,model,status,finished_at,user_id) "
                         "VALUES ('slow-outcome','visible','fixture','fixture','running','','owner')")
        kw['completion_callback'](outcome='completed', visible_run_id='slow-outcome')
        return True

    monkeypatch.setattr('core.services.visible_autonomous_run.start_autonomous_run', starter)
    assert w._start_run('ignored', session_id=claim['session_id'], user_id='owner',
                        kilde_id=claim['kilde_id'], admission_claim=claim)
    assert row_for(world, claim)['admission_state'] == 'accepted'
    assert inbox_state.afregn_terminale_claims('owner')['afregnet'] == 0
    with world[0].connect() as conn:
        conn.execute("UPDATE visible_runs SET status='completed', finished_at='now' "
                     "WHERE run_id='slow-outcome'")
    assert inbox_state.afregn_terminale_claims('owner')['afregnet'] == 1
    assert row_for(world, claim)['status'] == 'done'
