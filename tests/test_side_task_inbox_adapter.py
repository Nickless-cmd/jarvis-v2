import pytest
from tests.inbox_admission_support import world
from core.services.inbox_source_adapters import source_event as real_source_event


def bound_task(world, *, sid=None, supplied=None):
    from core.services import side_tasks, session_mandate
    from core.identity.workspace_context import set_context, reset_context
    origin = sid or world[3]
    token = set_context(workspace_name='owner', user_id='owner', role='owner', session_id=origin)
    try:
        result = side_tasks.flag(title='Synthetic task', prompt='Read fixture inbox',
            autonomy_mode='inspect', session_id=supplied or origin,
            intake={'kind': 'fixture'})
        tid = result['side_task_id']
        # Existing intake intentionally starts notify-only; owner handover normally
        # selects inspect. Set that through the existing record for this fixture.
        with side_tasks.med_laas(side_tasks._STATE_KEY):
            rows = side_tasks._load_all()
            next(r for r in rows if r['side_task_id'] == tid)['autonomy_mode'] = 'inspect'
            side_tasks._save_all(rows)
        mandate = session_mandate.grant('Synthetic task authority', session_id=origin,
            covers=['side_task.run'], owner_role='owner', owner_principal='owner')
        assert side_tasks.authorize_by_mandate(tid, mandate_id=mandate['mandate_id'],
                                              session_id=origin)['status'] == 'ok'
        return tid, mandate['mandate_id']
    finally:
        reset_context(token)


def test_real_source_exact_code_home_and_restart(world, monkeypatch):
    from core.services import side_task_inbox_adapter as adapter, inbox_binding as binding
    tid, _ = bound_task(world)
    result = adapter.submit(tid)
    assert result['status'] == 'queued', result
    assert result['post']['session_id'] == world[3]
    monkeypatch.setattr(binding, '_resolvers', {})
    assert binding.decision_for_item(result['post'], action='read').allowed


@pytest.mark.parametrize('bad', ['chat', 'forged', 'legacy', 'revoked'])
def test_unproven_or_revoked_origin_never_relocates(world, bad):
    from core.services import side_task_inbox_adapter as adapter, side_tasks, session_mandate
    tid, mid = bound_task(world, sid=world[4] if bad == 'chat' else None,
                         supplied=world[4] if bad == 'forged' else None)
    if bad == 'legacy':
        with side_tasks.med_laas(side_tasks._STATE_KEY):
            rows = side_tasks._load_all()
            next(r for r in rows if r['side_task_id'] == tid).pop('inbox_origin', None)
            side_tasks._save_all(rows)
    if bad == 'revoked':
        session_mandate.revoke(mid, reason='fixture revocation')
    result = adapter.submit(tid)
    assert result['status'] == 'parked', result
    assert result['post']['session_id'] == ''


def test_dispatch_registers_only_and_source_receipt_binds_exact_run(world, monkeypatch):
    from core.services import side_task_inbox_adapter as adapter, inbox_source_adapters as adapters
    from core.services import side_tasks, autonomous_side_task_dispatcher as dispatcher
    from core.runtime import db_inbox_admission as claims, db_inbox_source_lifecycle as life
    tid, _ = bound_task(world)
    monkeypatch.setattr(dispatcher, '_idle_long_enough', lambda: True)
    monkeypatch.setattr(dispatcher, '_daily_budget_allows', lambda: True)
    monkeypatch.setattr(adapters, 'source_event', real_source_event)
    from core.services import visible_autonomous_run
    monkeypatch.setattr(visible_autonomous_run, 'start_autonomous_run', lambda *a, **k: pytest.fail('producer bypass'))
    result = dispatcher.dispatch_one()
    assert result['started'] == 0 and result['queued'] == 1
    post = adapter.submit(tid)['post']
    claim = claims.claim_item(post)['claim']
    assert claims.start_claim(claim)
    assert claims.accept_claim(claim, run_id='exact-run', session_id=world[3])
    assert life.deliver(claim, run_id='exact-run', event='accepted')
    assert life.deliver(claim, run_id='exact-run', event='accepted')
    source = side_tasks.get(tid)
    assert source['arbejds_run_id'] == 'exact-run' and source['arbejds_session'] == world[3]
    assert source['autonomy_attempts'] == 1
    assert claims.settle_claim(claim, run_id='exact-run', outcome='completed')
    assert life.deliver(claim, run_id='exact-run', event='terminal')
    assert side_tasks.get(tid)['status'] == 'paused'  # turn completion is not task completion


@pytest.mark.parametrize('legacy', [False, True])
def test_snooze_registration_uses_durable_origin_never_latest_home(world, monkeypatch, legacy):
    from datetime import UTC, datetime, timedelta
    from core.services import side_tasks, side_task_inbox_adapter as adapter
    from core.identity import owner_resolver
    tid, _ = bound_task(world)
    due = (datetime.now(UTC) + timedelta(hours=1)).isoformat()
    with side_tasks.med_laas(side_tasks._STATE_KEY):
        rows = side_tasks._load_all()
        row = next(r for r in rows if r['side_task_id'] == tid)
        row['not_before'] = due
        row['arbejds_session'] = 'auto-heartbeat-legacy-logbook'
        if legacy:
            row.pop('inbox_origin', None)
        side_tasks._save_all(rows)
    monkeypatch.setattr(owner_resolver, 'resolve_owner_app_session',
                        lambda: pytest.fail('must never guess latest owner home'))
    key = side_tasks._book_vaekning(side_tasks.get(tid))
    result = adapter.submit(tid)
    if legacy:
        assert key == '' and result['status'] == 'deduped'
        from core.services.inbox_binding import decision_for_item
        assert not decision_for_item(result['post'], action='read').allowed
        assert side_tasks._book_vaekning(side_tasks.get(tid)) == ''
        assert result['post']['session_id'] == ''
    else:
        assert key and result['status'] == 'deduped'
        assert result['post']['session_id'] == world[3]
        assert result['post']['binding']['due_at'] == due
