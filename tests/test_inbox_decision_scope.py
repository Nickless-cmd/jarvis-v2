"""Inbox source decisions require the current bound scope at the effect boundary."""
from dataclasses import replace
import pytest
from tests.inbox_admission_support import world, register

@pytest.fixture
def decisions(world, monkeypatch):
    from core.identity.workspace_context import set_context, reset_context
    from core.services import inbox_state, inbox_source_adapters
    actual_adapter = inbox_source_adapters.adapter
    monkeypatch.setattr(inbox_source_adapters, 'adapter',
        lambda kind: None if kind == 'self_wakeup' else actual_adapter(kind))
    token = set_context(workspace_name='owner', user_id='owner', role='owner', session_id=world[3])
    effects = []
    def consume(row):
        effects.append(row['kilde_id'])
        return {'status': 'ok'}
    monkeypatch.setattr(inbox_state, '_luk_kilden', consume)
    yield inbox_state, effects
    reset_context(token)


def decide(api, action, item_id):
    return api.done('owner', item_id, bevis='fixture completed') if action == 'done' else api.drop('owner', item_id, 'explicit fixture decision')


@pytest.mark.parametrize('action', ['done', 'drop'])
def test_other_home_cannot_be_decided_by_bare_owner(world, decisions, action):
    api, effects = decisions
    auth = world[-1]('self_wakeup', sid=world[4])
    post = register(world, auth)['post']
    result = decide(api, action, post['kilde_id'])
    assert result['status'] != 'ok'
    assert world[1].hent(bruger_id='owner', kilde_id=post['kilde_id'])['status'] == 'aaben'
    assert effects == []


@pytest.mark.parametrize('action', ['done', 'drop'])
def test_unbound_owner_row_is_parked_without_effect(world, decisions, action):
    api, effects = decisions
    world[1].opret_eller_hent(bruger_id='owner', kildetype='job', kilde_id='legacy',
        verificeret_ejer='jarvis', kraever_handling=True, beskrivelse='legacy')
    result = decide(api, action, 'legacy')
    assert result['status'] != 'ok'
    assert world[1].hent(bruger_id='owner', kilde_id='legacy')['status'] == 'aaben'
    assert effects == []


@pytest.mark.parametrize('action', ['done', 'drop'])
def test_revoked_source_revision_cannot_be_decided(world, decisions, action):
    api, effects = decisions
    auth = world[-1]('self_wakeup')
    post = register(world, auth)['post']
    world[5][(auth.source_id, auth.occurrence_id)] = replace(auth, revision=2)
    result = decide(api, action, post['kilde_id'])
    assert result['status'] != 'ok'
    assert world[1].hent(bruger_id='owner', kilde_id=post['kilde_id'])['status'] == 'aaben'
    assert effects == []


@pytest.mark.parametrize('action', ['done', 'drop'])
def test_missing_current_home_is_not_owner_wide_decision(world, decisions, action):
    from core.identity.workspace_context import set_context, reset_context
    api, effects = decisions
    post = register(world, world[-1]('self_wakeup'))['post']
    token = set_context(workspace_name='owner', user_id='owner', role='owner', session_id='')
    try:
        result = decide(api, action, post['kilde_id'])
    finally:
        reset_context(token)
    assert result['status'] != 'ok'
    assert world[1].hent(bruger_id='owner', kilde_id=post['kilde_id'])['status'] == 'aaben'
    assert effects == []


def test_source_only_legacy_lookup_does_not_create_authority(world, decisions, monkeypatch):
    api, effects = decisions
    monkeypatch.setattr(api, '_find_i_kilderne', lambda *args: ('wakeup', 'source-only'))
    assert decide(api, 'done', 'source-only')['status'] != 'ok'
    assert world[1].hent(bruger_id='owner', kilde_id='source-only') is None
    assert effects == []


def test_side_task_id_does_not_bypass_binding(world, decisions, monkeypatch):
    from core.services import side_tasks
    api, effects = decisions
    monkeypatch.setattr(api, '_ejer_id', lambda: 'owner')
    monkeypatch.setattr(side_tasks, 'get', lambda _: {'id': 'side-legacy', 'status': 'pending'})
    calls = []
    monkeypatch.setattr(side_tasks, 'resolve', lambda *a, **k: calls.append((a,k)) or {'status': 'ok'})
    assert decide(api, 'done', 'side-legacy')['status'] != 'ok'
    assert calls == [] and effects == []


@pytest.mark.parametrize('action', ['done', 'drop'])
def test_explicit_decision_same_current_home_remains_usable(world, decisions, action):
    api, effects = decisions
    post = register(world, world[-1]('self_wakeup'))['post']
    result = decide(api, action, post['kilde_id'])
    assert result['status'] == 'ok'
    assert world[1].hent(bruger_id='owner', kilde_id=post['kilde_id'])['status'] == action
    assert effects == ([post['kilde_id']] if action == 'done' else [])


def test_done_does_not_report_dropped_item_as_completed(world, decisions):
    api, effects = decisions
    post = register(world, world[-1]('self_wakeup'))['post']
    assert decide(api, 'drop', post['kilde_id'])['status'] == 'ok'
    assert decide(api, 'done', post['kilde_id'])['status'] != 'ok'
    assert world[1].hent(bruger_id='owner', kilde_id=post['kilde_id'])['status'] == 'drop'
    assert effects == []


def test_idempotent_same_decision_and_conflicting_terminal_state(world, decisions):
    api, effects = decisions
    post_done = register(world, world[-1]('self_wakeup', source='src-done'))['post']
    first = decide(api, 'done', post_done['kilde_id'])
    assert first['status'] == 'ok'
    assert effects == [post_done['kilde_id']]
    second = decide(api, 'done', post_done['kilde_id'])
    assert second['status'] == 'ok'
    assert second.get('allerede') == 'done'
    assert effects == [post_done['kilde_id']]
    conflict_drop = decide(api, 'drop', post_done['kilde_id'])
    assert conflict_drop['status'] != 'ok'
    assert world[1].hent(bruger_id='owner', kilde_id=post_done['kilde_id'])['status'] == 'done'
    assert effects == [post_done['kilde_id']]

    post_drop = register(world, world[-1]('self_wakeup', source='src-drop'))['post']
    assert decide(api, 'drop', post_drop['kilde_id'])['status'] == 'ok'
    repeat_drop = decide(api, 'drop', post_drop['kilde_id'])
    assert repeat_drop['status'] == 'ok'
    assert repeat_drop.get('allerede') == 'drop'
    assert decide(api, 'done', post_drop['kilde_id'])['status'] != 'ok'
    assert world[1].hent(bruger_id='owner', kilde_id=post_drop['kilde_id'])['status'] == 'drop'
    assert effects == [post_done['kilde_id']]


def test_nested_pooled_authority_lookup_does_not_rollback_decision_tx(world, decisions):
    from core.runtime.db_core import connect
    api, effects = decisions
    binding = world[2]
    scope = binding._session_scope('owner', world[3])
    auth = binding.SourceAuthority(
        scope, 'self_wakeup', 'nested-src', '1', 'booking:verified', 1,
        wake_allowed=True, lineage='local:origin-run',
    )
    lookups = []
    def pooled_resolver(source, occurrence):
        with connect() as conn:
            row = conn.execute('SELECT session_id FROM chat_sessions WHERE session_id=?', (world[3],)).fetchone()
            lookups.append(row['session_id'] if row else '')
        return auth if (source, occurrence) == ('nested-src', '1') else None
    binding.register_source_authority('self_wakeup', pooled_resolver)
    post = register(world, auth)['post']
    result = decide(api, 'done', post['kilde_id'])
    assert result['status'] == 'ok'
    assert lookups and all(sid == world[3] for sid in lookups)
    assert world[1].hent(bruger_id='owner', kilde_id=post['kilde_id'])['status'] == 'done'
    assert effects == [post['kilde_id']]


def test_source_callback_runs_outside_sqlite_writer_under_durable_fence(world, decisions, monkeypatch):
    from core.runtime import db_core, db_inbox_admission as claims
    api, _ = decisions
    auth = world[-1]('self_wakeup', source='fence-src')
    post = register(world, auth)['post']
    observations = {}

    def inspecting_consume(row):
        live = world[1].hent(bruger_id='owner', kilde_id=post['kilde_id'])
        observations['state_during_callback'] = (live['status'], live['admission_state'])
        # Separate dedicated writer must acquire BEGIN IMMEDIATE without SQLite lock contention.
        with db_core._make_connection(db_core.ClosingConnection) as conn:
            conn.execute('BEGIN IMMEDIATE')
            conn.execute('SELECT 1').fetchone()
            observations['separate_writer_ok'] = True
        observations['claim_during'] = claims.claim_item(post)['status']
        observations['drop_during'] = api.drop('owner', post['kilde_id'], 'race drop')['status']
        observations['done_during'] = api.done('owner', post['kilde_id'], bevis='race done')['status']
        observations['rebind_during'] = claims.rebind_item(post, auth, reason='race rebind')['status']
        return {'status': 'ok'}

    monkeypatch.setattr(api, '_luk_kilden', inspecting_consume)
    result = api.done('owner', post['kilde_id'], bevis='done under fence')
    assert result['status'] == 'ok'
    assert observations['state_during_callback'] == ('aaben', 'accepting')
    assert observations['separate_writer_ok'] is True
    assert observations['claim_during'] == 'denied'
    assert observations['drop_during'] != 'ok'
    assert observations['done_during'] != 'ok'
    assert observations['rebind_during'] == 'denied'
    final = world[1].hent(bruger_id='owner', kilde_id=post['kilde_id'])
    assert final['status'] == 'done'
    assert final['admission_state'] == 'terminal'
    assert final['source_terminal_ack'] == 1


@pytest.mark.parametrize('failure_mode', ['error_dict', 'exception'])
def test_source_effect_failure_parks_reconcile_without_done_or_replay(world, decisions, monkeypatch, failure_mode):
    from core.runtime import db_inbox_admission as claims
    api, _ = decisions
    post = register(world, world[-1]('self_wakeup', source=f'fail-{failure_mode}'))['post']
    calls = []

    def failing_consume(row):
        calls.append(row['kilde_id'])
        if failure_mode == 'exception':
            raise RuntimeError('source lock crashed')
        return {'status': 'fejl', 'error': 'source write failed'}

    monkeypatch.setattr(api, '_luk_kilden', failing_consume)
    first = api.done('owner', post['kilde_id'], bevis='attempt')
    assert first['status'] != 'ok'
    parked = world[1].hent(bruger_id='owner', kilde_id=post['kilde_id'])
    assert parked['status'] == 'aaben'
    assert parked['admission_state'] == 'needs_reconcile'
    assert parked['source_terminal_ack'] == 0
    assert parked['source_callback_error']
    assert claims.claim_item(post)['status'] == 'denied'
    assert api.done('owner', post['kilde_id'], bevis='replay')['status'] != 'ok'
    assert api.drop('owner', post['kilde_id'], 'drop parked')['status'] != 'ok'
    assert calls == [post['kilde_id']]


@pytest.mark.parametrize('action', ['done', 'drop'])
def test_native_agent_result_requires_inbox_ack(world, decisions, action):
    api, effects = decisions
    post = register(world, world[-1]('agent_result', source='ar-1'))['post']
    result = decide(api, action, post['kilde_id'])
    assert result['status'] != 'ok'
    assert result.get('reason') == 'use_inbox_ack'
    assert world[1].hent(bruger_id='owner', kilde_id=post['kilde_id'])['status'] == 'aaben'
    assert effects == []


def test_automatic_routine_cannot_be_manually_faked_completed(world, decisions):
    api, effects = decisions
    post = register(world, world[-1]('routine', source='rt-1'))['post']
    result = decide(api, 'done', post['kilde_id'])
    assert result['status'] != 'ok'
    assert world[1].hent(bruger_id='owner', kilde_id=post['kilde_id'])['status'] == 'aaben'
    assert effects == []


@pytest.mark.parametrize('action', ['done', 'drop'])
@pytest.mark.parametrize('state', ['starting', 'accepting', 'accepted', 'needs_reconcile'])
def test_inflight_starting_accepting_accepted_reconcile_cannot_be_decided(world, decisions, action, state):
    from core.runtime import db_inbox_admission as claims
    api, effects = decisions
    post = register(world, world[-1]('self_wakeup', source='inflight-' + state))['post']
    claim = claims.claim_item(post)['claim']
    assert claims.start_claim(claim)
    if state == 'accepted':
        assert claims.accept_claim(claim, run_id='run-inflight', session_id=world[3])
    elif state in {'accepting', 'needs_reconcile'}:
        assert claims.prepare_accept_claim(claim, run_id='run-inflight', session_id=world[3])
        if state == 'needs_reconcile':
            assert claims.park_prestart_claim(claim, run_id='run-inflight')
    assert decide(api, action, post['kilde_id'])['status'] != 'ok'
    current = world[1].hent(bruger_id='owner', kilde_id=post['kilde_id'])
    assert current['status'] == 'aaben'
    assert current['admission_state'] == state
    assert effects == []


@pytest.mark.parametrize('action', ['done', 'drop'])
def test_foreign_principal_archived_session_and_deleted_user_denied(world, decisions, action):
    from core.identity.workspace_context import set_context, reset_context
    from core.runtime.db_core import connect
    from core.services import chat_sessions
    api, effects = decisions
    post = register(world, world[-1]('self_wakeup', source='sec-1'))['post']

    t_other = set_context(workspace_name='other', user_id='other', role='member')
    try:
        other_sid = chat_sessions.create_chat_session(
            kind='code', workspace_kind='container', workspace_root='/fixture/other',
        )['id']
    finally:
        reset_context(t_other)

    t_foreign = set_context(workspace_name='other', user_id='other', role='member', session_id=other_sid)
    try:
        assert decide(api, action, post['kilde_id'])['status'] != 'ok'
        other_res = (
            api.done('other', post['kilde_id'], bevis='spoof')
            if action == 'done'
            else api.drop('other', post['kilde_id'], 'spoof')
        )
        assert other_res['status'] != 'ok'
    finally:
        reset_context(t_foreign)

    with connect() as conn:
        conn.execute('UPDATE chat_sessions SET archived=1 WHERE session_id=?', (world[3],))
    assert decide(api, action, post['kilde_id'])['status'] != 'ok'
    with connect() as conn:
        conn.execute('UPDATE chat_sessions SET archived=0 WHERE session_id=?', (world[3],))
        conn.execute("UPDATE users SET deleted_at='2026-01-02' WHERE user_id='owner'")
    assert decide(api, action, post['kilde_id'])['status'] != 'ok'
    assert world[1].hent(bruger_id='owner', kilde_id=post['kilde_id'])['status'] == 'aaben'
    assert effects == []


def test_concurrent_done_vs_drop_race_has_single_consistent_winner(world, decisions):
    import threading
    from core.identity.workspace_context import set_context, reset_context
    api, effects = decisions
    post = register(world, world[-1]('self_wakeup', source='race-src'))['post']
    barrier = threading.Barrier(2)
    results = {}

    def worker(kind):
        tok = set_context(workspace_name='owner', user_id='owner', role='owner', session_id=world[3])
        try:
            barrier.wait(timeout=5)
            results[kind] = decide(api, kind, post['kilde_id'])
        finally:
            reset_context(tok)

    t1 = threading.Thread(target=worker, args=('done',))
    t2 = threading.Thread(target=worker, args=('drop',))
    t1.start()
    t2.start()
    t1.join(timeout=10)
    t2.join(timeout=10)

    winners = [k for k, v in results.items() if v.get('status') == 'ok']
    assert len(winners) == 1
    winner = winners[0]
    final = world[1].hent(bruger_id='owner', kilde_id=post['kilde_id'])
    assert final['status'] == winner
    assert effects == ([post['kilde_id']] if winner == 'done' else [])


def _make_side_task_record(tid, session_id, *, extra=None):
    from core.services import side_task_inbox_adapter as adapter
    origin = adapter.capture_origin('owner', session_id)
    assert origin is not None
    rec = {
        'side_task_id': tid,
        'id': tid,
        'title': f'Task {tid}',
        'prompt': f'Execute real side task {tid}',
        'status': 'pending',
        'owner_user_id': 'owner',
        'origin_session_id': session_id,
        'autonomy_mode': 'inspect',
        'mandate_required': True,
        'autonomy_attempts': 0,
        'max_tool_calls': 12,
        'max_minutes': 20,
        'created_at': '2026-01-01T00:00:00+00:00',
        'updated_at': '2026-01-01T00:00:00+00:00',
        'inbox_origin': origin,
        'authorization': {
            'kind': 'owner_accept',
            'accepted_by': 'owner',
            'authorized_at': '2026-01-01T00:00:00+00:00',
            'inbox_authorized': True,
            'inbox_revision': 1,
        },
        'transition_history': [],
        'inbox_receipts': [],
    }
    if extra:
        rec.update(extra)
    from core.services import side_tasks
    rec['authorization']['content_hash'] = side_tasks.content_hash(rec['title'], rec['prompt'])
    return rec


def test_side_task_real_adapter_done_drop_cleanup_and_no_other_home_effect(world, monkeypatch):
    from core.identity.workspace_context import set_context, reset_context
    from core.services import inbox_state, side_tasks, side_task_inbox_adapter as adapter
    token = set_context(workspace_name='owner', user_id='owner', role='owner', session_id=world[3])
    try:
        cancelled_wakeups = []
        monkeypatch.setattr(side_tasks, '_annuller_vaekning_id', lambda vid: cancelled_wakeups.append(vid) or True)

        rec_clean = _make_side_task_record('side-clean1', world[3], extra={
            'not_before': '2026-01-02T00:00:00+00:00',
            'vaekning_id': 'wake-side-clean1',
            'autonomy_lease_owner': 'worker-1',
            'autonomy_lease_until': '2026-12-20T23:00:00+00:00',
            'autonomy_retry_after': '2026-01-02T00:00:00+00:00',
        })
        rec_idem = _make_side_task_record('side-idem1', world[3])
        rec_drop = _make_side_task_record('side-drop1', world[3], extra={
            'vaekning_id': 'wake-side-drop1',
            'autonomy_lease_owner': 'worker-2',
            'autonomy_lease_until': '2026-12-20T23:00:00+00:00',
        })
        side_tasks._save_all([rec_clean, rec_idem, rec_drop])

        # Same-home legacy background row closes; other-home background row and bound wakeup stay untouched.
        world[1].opret_eller_hent(
            bruger_id='owner', kildetype='background_attention',
            kilde_id='background-side-task-side-clean1', beskrivelse='same home',
            session_id=world[3],
        )
        world[1].opret_eller_hent(
            bruger_id='owner', kildetype='background_attention',
            kilde_id='background-side-task-side-clean1-other', beskrivelse='other home',
            session_id=world[4],
        )
        other_home_wake = register(world, world[-1]('self_wakeup', sid=world[4], source='other-home-wake'))['post']

        p_clean = register(world, adapter.resolve_authority('side-clean1', 'attempt:1'))['post']
        res_clean = inbox_state.done('owner', p_clean['kilde_id'], bevis='verified fix with full cleanup')
        assert res_clean['status'] == 'ok'
        assert res_clean['type'] == 'side_task'
        saved_clean = side_tasks.get('side-clean1')
        assert saved_clean['status'] == 'completed'
        assert saved_clean['bevis'] == 'verified fix with full cleanup'
        assert saved_clean['lukket_af'] == 'inbox'
        assert saved_clean.get('resolved_at')
        assert saved_clean.get('inbox_receipts')
        assert saved_clean.get('transition_history')
        for key in ('not_before', 'vaekning_id', 'autonomy_lease_owner', 'autonomy_lease_until', 'autonomy_retry_after'):
            assert key not in saved_clean
        assert cancelled_wakeups == ['wake-side-clean1']
        assert world[1].hent(bruger_id='owner', kilde_id=p_clean['kilde_id'])['status'] == 'done'
        assert world[1].hent(bruger_id='owner', kilde_id='background-side-task-side-clean1')['status'] == 'done'
        assert world[1].hent(bruger_id='owner', kilde_id='background-side-task-side-clean1-other')['status'] == 'aaben'
        assert world[1].hent(bruger_id='owner', kilde_id=other_home_wake['kilde_id'])['status'] == 'aaben'

        # Exact-binding terminal side task supports idempotent done and rejects conflicting drop.
        p_idem = register(world, adapter.resolve_authority('side-idem1', 'attempt:1'))['post']
        assert inbox_state.done('owner', p_idem['kilde_id'], bevis='completed exact side task')['status'] == 'ok'
        repeat = inbox_state.done('owner', p_idem['kilde_id'], bevis='completed exact side task')
        assert repeat['status'] == 'ok'
        assert repeat.get('allerede') == 'done'
        assert inbox_state.drop('owner', p_idem['kilde_id'], 'conflicting drop')['status'] != 'ok'
        assert side_tasks.get('side-idem1')['status'] == 'completed'

        # Positive drop with reason + terminal cleanup + conflicting done rejected.
        p_drop = register(world, adapter.resolve_authority('side-drop1', 'attempt:1'))['post']
        res_drop = inbox_state.drop('owner', p_drop['kilde_id'], 'superseded by owner decision')
        assert res_drop['status'] == 'ok'
        assert res_drop['type'] == 'side_task'
        saved_drop = side_tasks.get('side-drop1')
        assert saved_drop['status'] == 'dismissed'
        assert saved_drop['dismiss_reason'] == 'superseded by owner decision'
        assert 'vaekning_id' not in saved_drop
        assert 'autonomy_lease_owner' not in saved_drop
        assert cancelled_wakeups == ['wake-side-clean1', 'wake-side-drop1']
        assert world[1].hent(bruger_id='owner', kilde_id=p_drop['kilde_id'])['status'] == 'drop'
        repeat_drop = inbox_state.drop('owner', p_drop['kilde_id'], 'superseded by owner decision')
        assert repeat_drop['status'] == 'ok'
        assert repeat_drop.get('allerede') == 'drop'
        assert inbox_state.done('owner', p_drop['kilde_id'], bevis='cannot revive dropped task')['status'] != 'ok'
    finally:
        reset_context(token)


def test_side_task_real_adapter_short_bevis_invalid_transition_cross_home_and_revoked_role(world, monkeypatch):
    from contextlib import contextmanager
    from core.identity.workspace_context import set_context, reset_context
    from core.runtime.db_core import connect
    from core.services import inbox_state, side_tasks, side_task_inbox_adapter as adapter
    token = set_context(workspace_name='owner', user_id='owner', role='owner', session_id=world[3])
    try:
        side_tasks._save_all([
            _make_side_task_record('side-val1', world[3]),
            _make_side_task_record('side-race1', world[3]),
            _make_side_task_record('side-role1', world[3]),
        ])
        p_val = register(world, adapter.resolve_authority('side-val1', 'attempt:1'))['post']

        # Short bevis (< _MIN_BEVIS=10) rejected before mutating source or fence.
        short = inbox_state.done('owner', p_val['kilde_id'], bevis='too short')
        assert short['status'] != 'ok'
        assert side_tasks.get('side-val1')['status'] == 'pending'
        assert world[1].hent(bruger_id='owner', kilde_id=p_val['kilde_id'])['admission_state'] == 'bound'

        # Cross-home decision denied.
        tok_other = set_context(workspace_name='owner', user_id='owner', role='owner', session_id=world[4])
        try:
            assert inbox_state.done('owner', p_val['kilde_id'], bevis='cross home evidence')['status'] != 'ok'
            assert inbox_state.drop('owner', p_val['kilde_id'], 'cross home reason')['status'] != 'ok'
        finally:
            reset_context(tok_other)
        assert side_tasks.get('side-val1')['status'] == 'pending'

        # Stale ContextVar role='owner' while durable DB users.role downgraded to member/guest MUST deny.
        for downgraded in ('member', 'guest'):
            with connect() as conn:
                conn.execute('UPDATE users SET role=? WHERE user_id=?', (downgraded, 'owner'))
            assert inbox_state.done('owner', p_val['kilde_id'], bevis='stale owner context')['status'] != 'ok'
            assert inbox_state.drop('owner', p_val['kilde_id'], 'stale owner context')['status'] != 'ok'
        assert side_tasks.get('side-val1')['status'] == 'pending'

        # Even with matching ContextVar role='member', owner_accept side_task denies under source lock.
        with connect() as conn:
            conn.execute('UPDATE users SET role=? WHERE user_id=?', ('member', 'owner'))
        tok_member = set_context(workspace_name='owner', user_id='owner', role='member', session_id=world[3])
        try:
            assert inbox_state.done('owner', p_val['kilde_id'], bevis='downgraded member attempt')['status'] != 'ok'
            assert side_tasks.get('side-val1')['status'] == 'pending'
            assert world[1].hent(bruger_id='owner', kilde_id=p_val['kilde_id'])['admission_state'] == 'bound'
        finally:
            reset_context(tok_member)
        with connect() as conn:
            conn.execute('UPDATE users SET role=? WHERE user_id=?', ('owner', 'owner'))

        # Invalid transition under source lock (mutated to invalid status before lock body) fails closed.
        p_race = register(world, adapter.resolve_authority('side-race1', 'attempt:1'))['post']
        real_med_laas = side_tasks.med_laas
        mutated = [False]

        @contextmanager
        def invalidating_lock(key):
            with real_med_laas(key):
                if not mutated[0]:
                    mutated[0] = True
                    rows = side_tasks._load_all()
                    for r in rows:
                        if r.get('side_task_id') == 'side-race1':
                            r['status'] = 'bogus_status'
                    side_tasks._save_all(rows)
                yield

        monkeypatch.setattr(side_tasks, 'med_laas', invalidating_lock)
        assert inbox_state.done('owner', p_race['kilde_id'], bevis='raced invalid status')['status'] != 'ok'
        assert world[1].hent(bruger_id='owner', kilde_id=p_race['kilde_id'])['status'] == 'aaben'
        assert world[1].hent(bruger_id='owner', kilde_id=p_race['kilde_id'])['admission_state'] == 'bound'
        monkeypatch.setattr(side_tasks, 'med_laas', real_med_laas)

        # Durable role revoked right before source lock runs -> denied under source lock, zero mutation.
        p_role = register(world, adapter.resolve_authority('side-role1', 'attempt:1'))['post']
        role_flipped = [False]

        @contextmanager
        def role_revoking_lock(key):
            with real_med_laas(key):
                if not role_flipped[0]:
                    role_flipped[0] = True
                    with connect() as conn:
                        conn.execute('UPDATE users SET role=? WHERE user_id=?', ('member', 'owner'))
                yield

        monkeypatch.setattr(side_tasks, 'med_laas', role_revoking_lock)
        assert inbox_state.done('owner', p_role['kilde_id'], bevis='raced role revocation')['status'] != 'ok'
        assert side_tasks.get('side-role1')['status'] == 'pending'
        assert world[1].hent(bruger_id='owner', kilde_id=p_role['kilde_id'])['admission_state'] == 'bound'
    finally:
        reset_context(token)


def test_side_task_real_adapter_failed_save_and_lost_commit_park_reconcile(world, monkeypatch):
    from core.identity.workspace_context import set_context, reset_context
    from core.runtime import db_inbox_admission as claims, db_inbox_decisions, db_inbox_source_lifecycle as lifecycle
    from core.services import inbox_source_adapters, inbox_state, side_tasks, side_task_inbox_adapter as adapter
    token = set_context(workspace_name='owner', user_id='owner', role='owner', session_id=world[3])
    try:
        cancelled = []
        monkeypatch.setattr(side_tasks, '_annuller_vaekning_id', lambda vid: cancelled.append(vid) or True)
        side_tasks._save_all([
            _make_side_task_record('side-savefail', world[3], extra={'vaekning_id': 'wake-no-cancel'}),
            _make_side_task_record('side-lostcommit', world[3]),
        ])
        p_fail = register(world, adapter.resolve_authority('side-savefail', 'attempt:1'))['post']
        p_lost = register(world, adapter.resolve_authority('side-lostcommit', 'attempt:1'))['post']

        # Failed state-file save parks in needs_reconcile without done receipt, wakeup cancel, or replay.
        real_save = side_tasks._save_all
        monkeypatch.setattr(side_tasks, '_save_all', lambda rows: (_ for _ in ()).throw(OSError('disk full')))
        res_fail = inbox_state.done('owner', p_fail['kilde_id'], bevis='attempting save failure')
        assert res_fail['status'] != 'ok'
        assert res_fail.get('reason') == 'needs_reconcile'
        parked = world[1].hent(bruger_id='owner', kilde_id=p_fail['kilde_id'])
        assert parked['status'] == 'aaben'
        assert parked['admission_state'] == 'needs_reconcile'
        assert parked['source_terminal_ack'] == 0
        assert parked['source_callback_error']
        assert cancelled == []
        assert claims.claim_item(p_fail)['status'] == 'denied'
        assert inbox_state.done('owner', p_fail['kilde_id'], bevis='no blind replay allowed')['status'] != 'ok'
        monkeypatch.setattr(side_tasks, '_save_all', real_save)

        # Lost SQLite commit after source persisted -> parked in needs_reconcile, never falsely ok.
        monkeypatch.setattr(
            db_inbox_decisions, 'commit_decision_fence',
            lambda *a, **k: (_ for _ in ()).throw(RuntimeError('sqlite commit lost')),
        )
        res_lost = inbox_state.done('owner', p_lost['kilde_id'], bevis='source persisted commit lost')
        assert res_lost['status'] != 'ok'
        assert res_lost.get('reason') == 'needs_reconcile'
        assert side_tasks.get('side-lostcommit')['status'] == 'completed'
        lost_row = world[1].hent(bruger_id='owner', kilde_id=p_lost['kilde_id'])
        assert lost_row['status'] == 'aaben'
        assert lost_row['admission_state'] == 'needs_reconcile'

        seen_events = []
        monkeypatch.setattr(inbox_source_adapters, 'source_event', lambda post, ev: seen_events.append((post['kilde_id'], ev)) or True)
        lifecycle.reconcile('owner')
        assert seen_events == []
    finally:
        reset_context(token)


def test_lifecycle_reconcile_never_confuses_decision_reservation_with_prestart_run(world, decisions, monkeypatch):
    from core.runtime import db_inbox_admission as claims, db_inbox_decisions, db_inbox_source_lifecycle as lifecycle
    from core.services import inbox_source_adapters
    api, _ = decisions

    p_dec = register(world, world[-1]('self_wakeup', source='orphan-dec'))['post']
    p_run = register(world, world[-1]('self_wakeup', source='prestart-run'))['post']

    # Reserve a canonical prestart run on p_run.
    claim_run = claims.claim_item(p_run)['claim']
    assert claims.start_claim(claim_run)
    assert claims.prepare_accept_claim(claim_run, run_id='run-prestart-1', session_id=world[3])

    # Reserve a decision fence on p_dec (simulating crash before Phase 3).
    res = db_inbox_decisions.reserve_or_settle_decision(
        bruger_id='owner', post_id=p_dec['kilde_id'], action='done',
        target_status=world[1].STATUS_DONE, grund='kvitteret',
        plan_source_effect=lambda *_: ('effect', '', ''),
    )
    assert res['status'] == 'reserved'
    dec_row = world[1].hent(bruger_id='owner', kilde_id=p_dec['kilde_id'])
    assert dec_row['admission_state'] == 'accepting'
    assert dec_row['admitted_run_id'] == ''
    assert dec_row['admission_reason'] == 'decision_pending:done'

    seen_events = []
    monkeypatch.setattr(inbox_source_adapters, 'source_event', lambda post, ev: seen_events.append((post['kilde_id'], ev)) or True)
    lifecycle.reconcile('owner')
    assert seen_events == []
    assert world[1].hent(bruger_id='owner', kilde_id=p_dec['kilde_id'])['admission_state'] == 'accepting'

    # Decision reconciler parks orphaned decision reservation without touching canonical prestart run.
    parked = db_inbox_decisions.reconcile_pending_decisions('owner')
    assert parked == [p_dec['kilde_id']]
    dec_after = world[1].hent(bruger_id='owner', kilde_id=p_dec['kilde_id'])
    assert dec_after['status'] == 'aaben'
    assert dec_after['admission_state'] == 'needs_reconcile'
    assert dec_after['admission_reason'] == 'decision_interrupted:done'
    run_after = world[1].hent(bruger_id='owner', kilde_id=p_run['kilde_id'])
    assert run_after['admission_state'] == 'accepting'
    assert run_after['admitted_run_id'] == 'run-prestart-1'
    assert run_after['admission_reason'] == 'prestart_incomplete'


def test_terminal_authority_drift_and_unavailable_source_handlers_fail_closed(world, monkeypatch):
    from core.identity.workspace_context import set_context, reset_context
    from core.services import inbox_state
    token = set_context(workspace_name='owner', user_id='owner', role='owner', session_id=world[3])
    from core.services import inbox_source_adapters
    from types import SimpleNamespace
    actual_adapter = inbox_source_adapters.adapter
    monkeypatch.setattr(inbox_source_adapters, 'adapter',
        lambda kind: SimpleNamespace() if kind == 'self_wakeup' else actual_adapter(kind))
    try:
        # A registered source without its decision hook must fail closed.
        auth_wake = world[-1]('self_wakeup', source='unpatched-wake')
        p_wake = register(world, auth_wake)['post']
        res_wake = inbox_state.done('owner', p_wake['kilde_id'], bevis='should fail closed')
        assert res_wake['status'] != 'ok'
        assert res_wake.get('reason') == 'self_wakeup_source_decision_unavailable'
        assert world[1].hent(bruger_id='owner', kilde_id=p_wake['kilde_id'])['status'] == 'aaben'
        assert world[1].hent(bruger_id='owner', kilde_id=p_wake['kilde_id'])['admission_state'] == 'bound'

        # Unvalidated source kind without adapter source_decision fails closed even with resolver.
        auth_nex = world[-1]('nexus', source='nex-no-handler')
        p_nex = register(world, auth_nex)['post']
        assert inbox_state.done('owner', p_nex['kilde_id'], bevis='no handler')['status'] != 'ok'
        assert inbox_state.drop('owner', p_nex['kilde_id'], 'no handler')['status'] != 'ok'

        # Isolate the synthetic resolver for the terminal drift unit check.
        monkeypatch.setattr(inbox_source_adapters, 'adapter',
            lambda kind: None if kind == 'self_wakeup' else actual_adapter(kind))
        # Terminal idempotency rejects lineage/due/wake/expiry drift on inactive authority.
        assert inbox_state.drop('owner', p_wake['kilde_id'], 'explicit drop')['status'] == 'ok'
        world[5][(auth_wake.source_id, auth_wake.occurrence_id)] = replace(
            auth_wake, active=False, lineage='local:drifted-lineage',
        )
        assert inbox_state.drop('owner', p_wake['kilde_id'], 'explicit drop')['status'] != 'ok'
        world[5][(auth_wake.source_id, auth_wake.occurrence_id)] = replace(auth_wake, active=False)
        repeat = inbox_state.drop('owner', p_wake['kilde_id'], 'explicit drop')
        assert repeat['status'] == 'ok'
        assert repeat.get('allerede') == 'drop'
    finally:
        reset_context(token)
