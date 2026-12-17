"""Batch scope comes from persisted run/session identity, never caller context."""
from datetime import UTC, datetime

import pytest


@pytest.fixture
def scoped_run(isolated_runtime):
    from core.identity import users
    from core.runtime.db import connect

    users.add_user(discord_id='batch-owner', name='Owner', role='owner', workspace='owner-ws')
    now = datetime.now(UTC).isoformat()

    def create(run_id='scope-run', *, uid='batch-owner', workspace='owner-ws',
               sid='chat-batch-owner', lane='visible', owner='batch-owner'):
        with connect() as conn:
            conn.execute('INSERT OR IGNORE INTO chat_sessions(session_id,title,created_at,updated_at,owner_user_id) VALUES(?,?,?,?,?)',
                         (sid, 'test', now, now, owner))
            conn.execute('INSERT INTO visible_runs(run_id,lane,provider,model,status,started_at,finished_at,user_id,session_id) VALUES(?,?,?,?,?,?,?,?,?)',
                         (run_id, lane, 'test', 'test', 'completed', now, now, uid, sid))
            conn.execute('INSERT INTO chat_messages(message_id,session_id,role,content,user_id,workspace_name,created_at) VALUES(?,?,?,?,?,?,?)',
                         (f'message-{run_id}', sid, 'user', 'Private scope input', uid, workspace, now))
        return run_id
    return create


@pytest.mark.parametrize('bad', [
    {'uid': ''}, {'workspace': ''}, {'lane': ''}, {'sid': ''},
    {'owner': ''}, {'owner': 'other'}, {'uid': 'unknown', 'owner': 'unknown'},
    {'workspace': 'other-ws'}, {'lane': 'untrusted'},
])
def test_unverified_run_binding_never_declares_batch_scope(scoped_run, bad):
    from core.memory.enrichment_scope import partition_for_run
    assert partition_for_run(scoped_run(**bad)) is None


def test_missing_run_and_missing_session_never_declare_batch_scope(scoped_run):
    from core.memory.enrichment_scope import partition_for_run
    from core.runtime.db import connect
    assert partition_for_run('missing-run') is None
    rid = scoped_run()
    with connect() as conn:
        conn.execute('DELETE FROM chat_sessions WHERE session_id=?', ('chat-batch-owner',))
    assert partition_for_run(rid) is None


def test_verified_same_scope_can_share_across_runs(scoped_run):
    from core.memory.enrichment_scope import partition_for_run
    a = partition_for_run(scoped_run('a'))
    b = partition_for_run(scoped_run('b'))
    assert a and a == b
    assert 'batch-owner' not in a and 'owner-ws' not in a


def test_real_primary_runs_share_only_with_the_same_execution_kind(scoped_run):
    from core.memory.enrichment_scope import partition_for_run
    visible = partition_for_run(scoped_run('visible-first', lane='primary'))
    next_visible = partition_for_run(scoped_run('visible-next', lane='primary'))
    autonomous = partition_for_run(scoped_run('autonomous-first', lane='primary'))
    assert visible and visible == next_visible
    assert autonomous and autonomous != visible
    assert partition_for_run(scoped_run('unknown-kind', lane='primary')) is None


@pytest.mark.parametrize('role, admitted', [('user', False), ('tool', True)])
def test_ambiguous_user_workspace_cannot_supply_batch_authority(scoped_run, role, admitted):
    from core.memory.enrichment_scope import partition_for_run
    from core.runtime.db import connect
    rid = scoped_run()
    with connect() as conn:
        conn.execute('INSERT INTO chat_messages(message_id,session_id,role,content,user_id,workspace_name,created_at) VALUES(?,?,?,?,?,?,?)',
                     ('other-workspace', 'chat-batch-owner', role, 'Other scope', 'batch-owner',
                      'other-ws', datetime.now(UTC).isoformat()))
    assert bool(partition_for_run(rid)) is admitted


@pytest.mark.parametrize('change', [
    {'sid': 'chat-other'}, {'lane': 'autonomous'},
    {'uid': 'batch-member', 'owner': 'batch-member', 'workspace': 'member-ws', 'sid': 'chat-member'},
])
def test_different_authority_scopes_never_share_partition(scoped_run, change):
    from core.identity import users
    from core.memory.enrichment_scope import partition_for_run
    users.add_user(discord_id='batch-member', name='Member', workspace='member-ws')
    a = partition_for_run(scoped_run('a'))
    b = partition_for_run(scoped_run('b', **change))
    assert a and b and a != b


def test_terminal_producer_passes_verified_scope_not_a_global_constant(scoped_run, monkeypatch):
    from core.identity import workspace_context
    from core.memory import private_layer_pipeline as pipeline
    from core.runtime import db_core
    from core.services import inner_voice_shadow
    calls = []
    monkeypatch.setattr(inner_voice_shadow, 'DB_PATH', db_core.DB_PATH)
    monkeypatch.setattr(pipeline, 'enrich_private_layers_async', lambda **kw: calls.append(kw))
    scoped_run('source-a')
    scoped_run('source-b', sid='chat-other')
    ctx = workspace_context.set_context(user_id='forged-caller', workspace_name='forged-ws', role='owner')
    try:
        for rid in ('source-a', 'source-b', 'unverified-source'):
            pipeline.write_private_terminal_layers(
                run_id=rid, work_id=rid, status='completed', started_at=None,
                finished_at=datetime.now(UTC).isoformat(), user_message_preview=None,
                work_preview=None, capability_id=None)
    finally:
        workspace_context.reset_context(ctx)
    assert [c['run_id'] for c in calls] == ['source-a', 'source-b', 'unverified-source']
    assert calls[0]['partition'] and calls[1]['partition']
    assert calls[0]['partition'] != calls[1]['partition']
    assert calls[2]['partition'] is None
