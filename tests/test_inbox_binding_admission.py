"""Rev3 exact-home authority: a label or address is not a wake capability."""
from __future__ import annotations

import pytest


def test_unknown_source_is_not_implicit_chat_permission():
    from core.services.wake_gateway import maa_vaekke_chat
    assert maa_vaekke_chat("new_unreviewed_producer") is False
    assert maa_vaekke_chat("") is False


def test_legacy_address_does_not_authorize_an_automatic_turn():
    from core.services.inbox_idle_waker import _maal_session
    assert _maal_session({"kildetype": "vaekning", "origin": "routine",
                          "session_id": "chat-code-A"}) == ""


def test_missing_context_does_not_read_implicit_owner(monkeypatch):
    from core.identity.workspace_context import reset_context, set_context
    from core.services import inbox_state
    monkeypatch.setattr(inbox_state, "_ejer_id", lambda: "owner")
    token = set_context(workspace_name="bjorn")
    try:
        assert inbox_state.laese_bruger() == ""
    finally:
        reset_context(token)


from tests.inbox_admission_support import world, register


def test_exact_code_home_never_latest_chat(world, monkeypatch):
    db, storage, binding, a, b, state, add = world
    from core.services import inbox_idle_waker as w
    monkeypatch.setattr('core.identity.owner_resolver.resolve_owner_target_session',
                        lambda: pytest.fail('latest session must not be queried'))
    auth = add()
    r = register(world, auth)
    assert r['status'] == 'queued', r
    assert w._maal_session(r['post']) == a
    assert not binding.item_in_scope(r['post'], binding._session_scope('owner', b))


@pytest.mark.parametrize('kind', ['nexus', 'side_task', 'agent_result', 'task_continuation', 'system_job'])
def test_closed_chat_source_policy(world, kind):
    _, _, binding, a, b, _, add = world
    auth = add(kind, b)
    assert binding.evaluate_authority(kind, auth.source_id, auth.occurrence_id).reason == 'source_policy'
    result = register(world, auth, bruger_id='owner', session_id=b)
    assert result['status'] == 'parked'
    assert result['post']['session_id'] == ''


@pytest.mark.parametrize('change', ['archived', 'kind', 'workspace_root', 'owner_user_id', 'deleted'])
def test_action_time_target_changes_deny_without_relocation(world, change):
    db, storage, binding, a, b, state, add = world
    from core.services.inbox_idle_waker import _maal_session
    auth = add()
    post = register(world, auth)['post']
    with db.connect() as conn:
        if change == 'deleted':
            conn.execute('DELETE FROM chat_sessions WHERE session_id=?', (a,))
        else:
            value = {'archived': 1, 'kind': 'chat', 'workspace_root': '/different',
                     'owner_user_id': 'other'}[change]
            conn.execute(f'UPDATE chat_sessions SET {change}=? WHERE session_id=?', (value, a))
    assert _maal_session(post) == ''
    assert binding.decision_for_item(post).reason == 'invalid_scope'


def test_revoked_authority_and_forged_target_park(world):
    from dataclasses import replace
    _, _, binding, a, b, state, add = world
    auth = add()
    assert register(world, auth, session_id=b)['grund'] == 'binding_mismatch'
    assert register(world, auth, bruger_id='other')['grund'] == 'binding_mismatch'
    post = register(world, auth)['post']
    state[(auth.source_id, auth.occurrence_id)] = replace(auth, active=False)
    assert binding.decision_for_item(post).reason == 'inactive_authority'


def test_duplicate_occurrence_conflict_and_untruncated_identity(world):
    from core.runtime.db_inbox_admission import occurrence_key
    auth = world[-1]()
    assert register(world, auth)['status'] == 'queued'
    assert register(world, auth)['status'] == 'deduped'
    assert register(world, auth, max_tool_calls=4)['status'] == 'conflict'
    assert occurrence_key('owner', 'nexus', 'x'*200+'a', '1') != occurrence_key('owner', 'nexus', 'x'*200+'b', '1')
    assert occurrence_key('owner', 'nexus', 'x', '1') != occurrence_key('owner', 'side_task', 'x', '1')


def test_claim_fences_duplicates_and_stale_release(world):
    from core.runtime import db_inbox_admission as claims
    _, storage, _, a, _, state, add = world
    post = register(world, add())['post']
    first = claims.claim_item(post)['claim']
    assert claims.claim_item(post)['status'] == 'denied'
    assert claims.release_claim(first)
    second = claims.claim_item(post)['claim']
    assert second['claim_epoch'] == first['claim_epoch'] + 1
    assert not claims.release_claim(first)
    assert claims.start_claim(second)
    assert claims.accept_claim(second, run_id='run-exact', session_id=a)
    assert not claims.release_claim(second, start_rejected=True)
    assert not claims.settle_claim(first, run_id='run-exact', outcome='completed')
    assert not claims.settle_claim(second, run_id='unrelated', outcome='completed')
    assert claims.settle_claim(second, run_id='run-exact', outcome='completed')
    assert storage.hent(bruger_id='owner', kilde_id=post['kilde_id'])['status'] == 'done'


def test_terminal_run_settles_stuck_accepted_claim_and_unblocks_session(world):
    """A lost completion callback (database is locked) must not block the session.

    Measured 21/12-2026: settle_claim raised OperationalError in the completion
    callback, the post stayed `accepted`, and claim_item then denied every new
    occurrence in the same session with `session_claimed`.
    """
    from core.runtime import db_inbox_admission as claims
    from core.runtime import db_visible
    from core.services import inbox_state
    db, storage, _, a, _, _, add = world
    first = register(world, add(occurrence='one'))['post']
    second = register(world, add(occurrence='two'))['post']
    claim = claims.claim_item(first)['claim']
    assert claims.start_claim(claim)
    assert claims.accept_claim(claim, run_id='run-terminal', session_id=a)
    with db.connect() as conn:
        db_visible.ensure_visible_tables(conn)
        conn.execute("INSERT INTO visible_runs(run_id,lane,provider,model,status,finished_at,user_id) "
                     "VALUES ('run-terminal','visible','fixture','fixture','completed','now','owner')")
    assert claims.claim_item(second)['reason'] == 'session_claimed'
    result = inbox_state.afregn_terminale_claims('owner')
    assert result['afregnet'] == 1, result
    row = storage.hent(bruger_id='owner', kilde_id=first['kilde_id'])
    assert row['admission_state'] == 'terminal' and row['status'] == 'done'
    assert claims.claim_item(second)['status'] == 'ok'


def test_accepted_post_with_missing_run_settles_after_margin_and_unblocks_session(world):
    """An accepted post whose admitted run never reached visible_runs must not block forever.

    Measured 30/12-2026: a self-wakeup was accepted with admitted_run_id that
    was absent from visible_runs; claim_item denied every new occurrence in the
    session with session_claimed for ~13 hours.
    """
    from datetime import UTC, datetime, timedelta
    from core.runtime import db_inbox_admission as claims
    from core.services import inbox_state
    db, storage, _, a, _, _, add = world
    first = register(world, add(occurrence='one'))['post']
    second = register(world, add(occurrence='two'))['post']
    claim = claims.claim_item(first)['claim']
    assert claims.start_claim(claim)
    assert claims.accept_claim(claim, run_id='run-missing', session_id=a)
    with db.connect() as conn:
        conn.execute(
            "UPDATE inbox_items SET sidste_vaekning_at=? WHERE bruger_id='owner' AND kilde_id=?",
            ((datetime.now(UTC) - timedelta(minutes=20)).isoformat(), first['kilde_id']),
        )
    assert claims.claim_item(second)['reason'] == 'session_claimed'
    result = inbox_state.afregn_terminale_claims('owner')
    assert result['afregnet'] == 1, result
    row = storage.hent(bruger_id='owner', kilde_id=first['kilde_id'])
    assert row['admission_state'] == 'terminal' and row['status'] == 'drop'
    assert row['afgjort_grund'] == 'admitted_run_missing'
    assert claims.claim_item(second)['status'] == 'ok'


def test_accepted_post_with_missing_run_is_not_touched_inside_margin(world):
    """A fresh accepted post may still get its run row; the sweep must wait."""
    from core.runtime import db_inbox_admission as claims
    from core.services import inbox_state
    _, storage, _, a, _, _, add = world
    first = register(world, add(occurrence='one'))['post']
    claim = claims.claim_item(first)['claim']
    assert claims.start_claim(claim)
    assert claims.accept_claim(claim, run_id='run-missing', session_id=a)
    result = inbox_state.afregn_terminale_claims('owner')
    assert result['afregnet'] == 0, result
    row = storage.hent(bruger_id='owner', kilde_id=first['kilde_id'])
    assert row['admission_state'] == 'accepted'


def test_revocation_between_claim_and_start_denies(world):
    from dataclasses import replace
    from core.runtime import db_inbox_admission as claims
    _, _, _, _, _, state, add = world
    auth = add()
    claim = claims.claim_item(register(world, auth)['post'])['claim']
    state[(auth.source_id, auth.occurrence_id)] = replace(auth, active=False)
    assert not claims.start_claim(claim)


def test_notify_only_and_future_due_never_start(world):
    from dataclasses import replace
    from core.services.inbox_idle_waker import _maal_session
    _, _, binding, _, b, state, add = world
    auth = add('reminder', b)
    state[(auth.source_id, auth.occurrence_id)] = replace(auth, wake_allowed=False)
    post = register(world, auth)['post']
    assert binding.decision_for_item(post).reason == 'notify_only'
    assert _maal_session(post) == ''
    assert binding.item_in_scope(post, auth.scope)
    auth2 = add('routine', b, occurrence='future', due_at='2999-01-01T00:00:00+00:00')
    assert _maal_session(register(world, auth2)['post']) == ''


def test_scoped_counts_before_limit_and_unavailable_is_not_known_empty(world):
    _, _, binding, a, b, state, add = world
    for n in range(7):
        register(world, add(occurrence=str(n)))
    register(world, add('routine', b, occurrence='foreign'))
    scope = binding._session_scope('owner', a)
    result = binding.scoped_items(scope, limit=2)
    assert result['total'] == 7 and len(result['items']) == 2
    def unavailable(*_):
        raise OSError('source database unavailable')
    binding._resolvers['nexus'] = unavailable
    result = binding.scoped_items(scope)
    assert result['status'] == 'partial'
    assert result['total'] is None
    assert result['unresolved'] == 7


def test_starting_outcome_not_retried_by_legacy_sweep_or_reset(world):
    from core.runtime import db_inbox_admission as claims
    from core.services import inbox_state
    _, storage, _, _, _, _, add = world
    post = register(world, add())['post']
    claim = claims.claim_item(post)['claim']
    assert claims.start_claim(claim)
    storage.nulstil_vaekning(bruger_id='owner', kilde_id=post['kilde_id'])
    inbox_state.afregn_doede_vaekninger('owner', mindste_alder_s=0)
    fresh = storage.hent(bruger_id='owner', kilde_id=post['kilde_id'])
    assert fresh['claim_token'] == claim['claim_token']
    assert fresh['admission_state'] == 'starting'
    assert claims.claim_item(post)['status'] == 'denied'


def test_one_busy_scope_does_not_block_independent_home(world, monkeypatch):
    from core.runtime import db_inbox_admission as claims
    from core.services import inbox_idle_waker as w
    _, _, _, a, b, _, add = world
    register(world, add())
    register(world, add('routine', b, occurrence='other'))
    monkeypatch.setattr(w, '_session_er_aktiv', lambda sid: sid == a)
    seen = []
    def recorder(text, **kw):
        seen.append(kw['session_id'])
        assert kw['admission_claim']['claim_token']
        return False  # no model transport in this test
    monkeypatch.setattr(w, '_start_run', recorder)
    assert w.vaek_paa_aabne_poster(bruger_id='owner')['vaekket'] == 0
    assert seen == [b]


def test_direct_start_without_claim_denied(monkeypatch):
    from core.services.inbox_idle_waker import _start_run
    monkeypatch.setattr('core.services.visible_autonomous_run.start_autonomous_run',
                        lambda *a, **k: pytest.fail('model start bypass'))
    assert _start_run('untrusted', session_id='chat-A', user_id='owner') is False


def test_durable_source_resolver_inside_claim_transaction(world):
    import json
    from core.runtime import db_inbox_admission as claims
    db, storage, binding, a, _, state, add = world
    auth = add()
    db.set_runtime_state_value('test-authority', binding.authority_dict(auth))
    def from_record(source, occurrence):
        raw = db.get_runtime_state_value('test-authority', None)
        return binding.authority_from_dict(raw) if raw else None
    binding._resolvers['nexus'] = from_record
    post = register(world, auth)['post']
    claim = claims.claim_item(post)['claim']
    assert claims.start_claim(claim)
    assert claims.accept_claim(claim, run_id='actual-allocated-id', session_id=a)
    fresh = storage.hent(bruger_id='owner', kilde_id=post['kilde_id'])
    assert fresh['admitted_run_id'] == 'actual-allocated-id'
    assert fresh['admission_state'] == 'accepted'


def test_explicit_rebind_fences_old_claim_and_registration_remains_idempotent(world, monkeypatch):
    from dataclasses import replace
    from core.runtime import db_inbox_admission as claims
    from core.services import background_start_reservation
    _, storage, binding, a, b, state, add = world
    monkeypatch.setattr(background_start_reservation, '_active_reason', lambda _: '')
    auth = add('routine')
    post = register(world, auth)['post']
    old_claim = claims.claim_item(post)['claim']
    new = replace(auth, scope=binding._session_scope('owner', b), revision=2)
    state[(auth.source_id, auth.occurrence_id)] = new
    assert claims.rebind_item(post, new, reason='explicit owner repair')['status'] == 'ok'
    assert not claims.start_claim(old_claim)
    assert not claims.release_claim(old_claim)
    repeated = register(world, new)
    assert repeated['status'] == 'deduped', repeated
    assert repeated['post']['binding_version'] == 2
    assert len(__import__('json').loads(repeated['post']['binding_history'])) == 1


def test_authenticated_scope_and_canonical_alias(world, monkeypatch):
    from core.identity.workspace_context import set_context, reset_context
    from core.identity import user_db
    db, _, binding, a, _, _, _ = world
    from core.services import keyring_store
    monkeypatch.setattr(keyring_store, '_keyring', lambda: None)
    db.update_user_row('owner', {'discord_id_enc': user_db._enc('owner', 'external-owner')})
    assert bool(db.get_runtime_state_value('user_dek:owner', ''))
    assert binding.canonical_owner('external-owner') == 'owner'
    token = set_context(workspace_name='owner', user_id='external-owner', role='owner', session_id=a)
    try:
        assert binding.current_inbox_scope().owner_id == 'owner'
        from core.services.inbox_state import laese_bruger
        assert laese_bruger() == 'owner'
    finally:
        reset_context(token)


@pytest.mark.parametrize('denial', ['false', 'exception'])
def test_mandatory_starter_hook_aborts_before_event_relay_or_thread(isolated_runtime, monkeypatch, denial):
    import threading
    from types import SimpleNamespace
    from core.services import visible_autonomous_run as starter, visible_runs as vr
    monkeypatch.setattr(vr, 'load_settings', lambda: SimpleNamespace(
        primary_model_lane='visible', visible_model_provider='p', visible_model_name='m',
        autonomous_model_provider='ap', autonomous_model_name='am'))
    monkeypatch.setattr('core.services.run_guard.blokeringsgrund', lambda *a: '')
    monkeypatch.setattr(threading.Thread, 'start', lambda *a: pytest.fail('thread started'))
    seen = []
    def admission(**kw):
        seen.append(kw)
        if denial == 'exception':
            raise OSError('durable storage unavailable')
        return False
    before = len([e for e in vr.event_bus.recent(limit=1000)
                  if e.get('kind') == 'runtime.autonomous_run_started'])
    assert starter.start_autonomous_run('synthetic', session_id='chat-synthetic',
                                        force_user_id='synthetic-owner', required_admission=admission,
                                        started_callback=lambda **_: pytest.fail('observability called')) is False
    assert len(seen) == 1 and seen[0]['visible_run_id']
    after = len([e for e in vr.event_bus.recent(limit=1000)
                 if e.get('kind') == 'runtime.autonomous_run_started'])
    assert before == after


def test_actual_starter_persists_exact_claim_before_thread_and_preserves_context(world, monkeypatch):
    import threading
    from types import SimpleNamespace
    from core.services import inbox_idle_waker as w, visible_runs as vr
    from core.services import background_start_reservation
    from core.identity.workspace_context import current_context_snapshot, current_session_id
    from core.runtime import db_inbox_admission as claims
    _, storage, _, a, _, _, add = world
    auth = add()
    post = register(world, auth)['post']
    claim = claims.claim_item(post)['claim']
    monkeypatch.setattr(background_start_reservation, '_active_reason', lambda _: '')
    monkeypatch.setattr('core.services.run_guard.blokeringsgrund', lambda *a: '')
    monkeypatch.setattr(vr, 'load_settings', lambda: SimpleNamespace(
        primary_model_lane='visible', visible_model_provider='p', visible_model_name='m',
        autonomous_model_provider='ap', autonomous_model_name='am'))
    observed = []
    def thread_boundary(thread):
        with background_start_reservation.reserve_background_start(a) as competing:
            assert not competing.acquired
        # The real starter reached transport boundary; no thread/provider runs.
        row = storage.hent(bruger_id='owner', kilde_id=post['kilde_id'])
        observed.append((row['admission_state'], row['admitted_run_id'],
                         current_context_snapshot(), current_session_id()))
    monkeypatch.setattr(threading.Thread, 'start', thread_boundary)
    assert w._start_run('ignored caller payload', session_id=a, user_id='owner',
                         kilde_id=post['kilde_id'], admission_claim=claim) is True
    assert len(observed) == 1
    assert observed[0][0] == 'accepted' and observed[0][1].startswith('autonomous-')
    assert observed[0][2]['user_id'] == 'owner'
    assert observed[0][2]['workspace'] == 'owner' and observed[0][3] == a


def test_two_occurrences_cannot_claim_competing_turns_in_same_home(world):
    from core.runtime import db_inbox_admission as claims
    _, _, _, _, _, _, add = world
    first = register(world, add(occurrence='one'))['post']
    second = register(world, add(occurrence='two'))['post']
    claim = claims.claim_item(first)['claim']
    assert claims.claim_item(second)['reason'] == 'session_claimed'
    assert claims.release_claim(claim)
    assert claims.claim_item(second)['status'] == 'ok'


def test_parked_repair_cannot_adopt_another_source_occurrence(world, monkeypatch):
    from core.runtime import db_inbox_admission as claims
    from core.services import background_start_reservation
    from core.services.wake_gateway import anmod_om_vaekning
    monkeypatch.setattr(background_start_reservation, '_active_reason', lambda _: '')
    post = anmod_om_vaekning(kilde='nexus', sag='unverified', tekst='park', bruger_id='owner',
                            source_kind='nexus', source_id='original', occurrence_id='one')['post']
    other = world[-1](source='different', occurrence='one')
    assert claims.rebind_item(post, other, reason='repair')['reason'] == 'source_mismatch'


def test_rebind_rechecks_revocation_under_transaction(world, monkeypatch):
    from dataclasses import replace
    from core.runtime import db_inbox_admission as claims
    from core.services import background_start_reservation
    _, _, _, _, _, state, add = world
    auth = add()
    post = register(world, auth)['post']
    def revoke_when_reserving(_):
        state[(auth.source_id, auth.occurrence_id)] = replace(auth, active=False)
        return ''
    monkeypatch.setattr(background_start_reservation, '_active_reason', revoke_when_reserving)
    assert claims.rebind_item(post, auth, reason='repair')['status'] == 'denied'
