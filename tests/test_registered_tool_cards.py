"""Registered cards require native execution evidence and an owned session."""

import pytest


@pytest.fixture(autouse=True)
def card_stream_capability():
    from core.services.flade_surface_provenance import stream_capability
    token = stream_capability.set(object())
    try:
        yield
    finally:
        stream_capability.reset(token)


def test_card_proof_is_scoped_and_rejects_tampering(isolated_runtime, monkeypatch):
    from core.identity import user_db, workspace_context
    from core.services import attachment_authorization, chat_sessions, keyring_store, tool_client_projection
    from core.services.tool_execution_trace import bind_execution
    from core.services.registered_tool_cards import remember_native, lookup_native, verify_card
    from core.tools.tool_scoping import set_tool_scope, reset_tool_scope
    user = user_db.create_user(email='card-proof@example.test', name='A', password='password123')
    uid = user['user_id']
    monkeypatch.setattr(attachment_authorization, 'current_verified_principal', lambda: uid)
    monkeypatch.setattr(tool_client_projection, '_enabled', lambda: True)
    monkeypatch.setattr(keyring_store, 'read_existing_headless_user_key', lambda *args, **kwargs: b'k' * 32)
    context = workspace_context.set_context(workspace_name=user['workspace'], user_id=uid, role='owner')
    tool_scope = set_tool_scope('chat')
    try:
        sid = chat_sessions.create_chat_session()['id']
        run = 'visible-' + '1' * 32
        result = {'status': 'ok', 'side_tasks': [
            {'owner_user_id': uid, 'title': 'Egen opgave', 'status': 'queued', 'prompt': 'SECRET'},
            {'owner_user_id': 'other', 'title': 'FOREIGN', 'status': 'queued'},
            {'title': 'OWNERLESS', 'status': 'queued'}]}
        with bind_execution('call-1', None, run_id=run, session_id=sid, tool_name='list_side_tasks'):
            remember_native('list_side_tasks', result)
        card = lookup_native(session_id=sid, run_id=run, call_id='call-1')
        assert card and 'Egen opgave' in card['text']
        assert all(secret not in repr(card) for secret in ('SECRET', 'FOREIGN', 'OWNERLESS'))
        assert verify_card(card, session_id=sid)
        assert not verify_card({**card, 'text': 'FORGED'}, session_id=sid)
        assert not verify_card({**card, 'tool': ['list_side_tasks']}, session_id=sid)
        assert not verify_card(card, session_id='other-session')
        assert lookup_native(session_id=sid, run_id=run, call_id='other') is None
        monkeypatch.setattr(attachment_authorization, 'current_verified_principal', lambda: '')
        assert not verify_card(card, session_id=sid)
        monkeypatch.setattr(attachment_authorization, 'current_verified_principal', lambda: uid)
        from core.runtime.db_core import connect
        with connect() as conn:
            conn.execute('DELETE FROM chat_sessions WHERE session_id=?', (sid,))
            conn.execute('INSERT INTO chat_sessions (session_id, title, created_at, updated_at, owner_user_id) VALUES (?, ?, ?, ?, ?)',
                         (sid, 'new', '2026-01-01', '2026-01-01', uid))
        assert not verify_card(card, session_id=sid)
    finally:
        reset_tool_scope(tool_scope)
        workspace_context.reset_context(context)


def test_real_native_tool_dispatch_records_only_classified_card(isolated_runtime, monkeypatch):
    from core.identity import user_db, workspace_context
    from core.services import attachment_authorization, chat_sessions, keyring_store, side_tasks, tool_client_projection
    from core.services.tool_execution_trace import bind_execution
    from core.services.registered_tool_cards import lookup_native
    from core.tools import simple_tools
    from core.tools.tool_scoping import set_tool_scope, reset_tool_scope
    user = user_db.create_user(email='card-gate@example.test', name='A', password='password123')
    uid = user['user_id']
    monkeypatch.setattr(attachment_authorization, 'current_verified_principal', lambda: uid)
    monkeypatch.setattr(keyring_store, 'read_existing_headless_user_key', lambda *args, **kwargs: b'k' * 32)
    monkeypatch.setattr(tool_client_projection, '_enabled', lambda: True)
    monkeypatch.setattr(side_tasks, 'list_open', lambda: [
        {'owner_user_id': uid, 'title': 'Egen opgave', 'status': 'queued', 'prompt': 'INTERNAL_SECRET'},
        {'owner_user_id': 'other', 'title': 'FOREIGN', 'status': 'queued'}])
    ctx = workspace_context.set_context(workspace_name=user['workspace'], user_id=uid, role='owner')
    scope = set_tool_scope('chat')
    try:
        sid = chat_sessions.create_chat_session()['id']
        run = 'visible-' + '2' * 32
        with bind_execution('call-2', None, run_id=run, session_id=sid, tool_name='list_side_tasks'):
            raw = simple_tools.execute_tool('list_side_tasks', {})
        assert raw['status'] == 'ok' and 'INTERNAL_SECRET' in repr(raw)
        card = lookup_native(session_id=sid, run_id=run, call_id='call-2')
        assert card and 'Egen opgave' in card['text']
        assert 'INTERNAL_SECRET' not in repr(card) and 'FOREIGN' not in repr(card)
    finally:
        reset_tool_scope(scope)
        workspace_context.reset_context(ctx)


@pytest.mark.asyncio
async def test_pause_signal_rejects_serialized_copy_and_reuse(monkeypatch):
    from core.services import tool_client_projection
    from core.services.projected_frame_provenance import remember_frame
    from core.services.visible_runs_sse_v2 import translate_to_v2
    monkeypatch.setattr(tool_client_projection, '_enabled', lambda: True)
    run = 'visible-' + 'e' * 32
    actual = remember_frame('event: routine_pause_available\ndata: {}\n\n', run_id=run)
    async def source():
        yield str(actual)
        yield actual
        yield actual
        yield 'event: done\ndata: {"status":"completed"}\n\n'
    frames = [f async for f in translate_to_v2(source(), run_id=run, session_id='session')]
    assert sum('routine_pause_available' in f for f in frames) == 1
    assert all('SECRET' not in f for f in frames)


import pytest


@pytest.mark.parametrize('content_protocol', [False, True])
def test_signed_card_survives_accumulation_and_authorized_history(isolated_runtime, monkeypatch, content_protocol):
    import json
    from core.identity import user_db, workspace_context
    from core.services import attachment_authorization, chat_sessions, keyring_store, tool_client_projection
    from core.services.run_autonomy_context import set_run_identity
    from core.services.tool_execution_trace import bind_execution
    from core.services.registered_tool_cards import remember_native, lookup_native
    from core.services.visible_followup_events import ToolResult
    from core.services.visible_turn_accumulator import TurnAccumulator
    from core.tools.tool_scoping import set_tool_scope, reset_tool_scope
    user = user_db.create_user(email='card-history@example.test', name='A', password='password123')
    uid = user['user_id']
    monkeypatch.setattr(attachment_authorization, 'current_verified_principal', lambda: uid)
    monkeypatch.setattr(keyring_store, 'read_existing_headless_user_key', lambda *args, **kwargs: b'k' * 32)
    monkeypatch.setattr(tool_client_projection, '_enabled', lambda: True)
    ctx = workspace_context.set_context(workspace_name=user['workspace'], user_id=uid, role='owner')
    scope = set_tool_scope('chat')
    try:
        sid = chat_sessions.create_chat_session()['id']
        workspace_context.set_session_id(sid)
        run = 'visible-' + '3' * 32
        set_run_identity(run, '')
        raw = {'status': 'ok', 'side_tasks': [{'owner_user_id': uid, 'title': 'Min opgave', 'status': 'queued', 'prompt': 'NEVER_CLIENT'}]}
        with bind_execution('call-3', None, run_id=run, session_id=sid, tool_name='list_side_tasks'):
            remember_native('list_side_tasks', raw)
        turn = TurnAccumulator(content_protocol=content_protocol)
        calls = [{'id': 'call-3', 'function': {'name': 'list_side_tasks', 'arguments': '{}'}}]
        results = [ToolResult(tool_call_id='call-3', tool_name='list_side_tasks', content=json.dumps(raw), status='ok',
                              client_card=lookup_native(session_id=sid, run_id=run, call_id='call-3'))]
        turn.add_tools(calls, results)
        blocks = turn.build_blocks('Done')
        assert any(block.get('registered_card') for block in blocks)
        session = {'messages': [{'id': 'message-' + 'a' * 32, 'role': 'assistant', 'content': 'Done', 'content_json': blocks}]}
        shown = tool_client_projection.project_historical_session(session, session_id=sid)
        rendered = json.dumps(shown, ensure_ascii=False)
        assert 'Min opgave' in rendered and 'NEVER_CLIENT' not in rendered and 'proof' not in rendered
    finally:
        reset_tool_scope(scope)
        workspace_context.reset_context(ctx)


@pytest.mark.asyncio
async def test_real_native_result_producer_emits_signed_card_without_changing_model_result(isolated_runtime, monkeypatch):
    import json
    from types import SimpleNamespace
    from core.identity import user_db, workspace_context
    from core.services import attachment_authorization, chat_sessions, keyring_store, side_tasks, tool_client_projection
    from core.services.tool_execution_trace import bind_execution
    from core.services.visible_first_pass_results import publish_first_pass_results
    from core.tools import simple_tools
    from core.tools.tool_scoping import set_tool_scope, reset_tool_scope
    user = user_db.create_user(email='card-producer@example.test', name='A', password='password123')
    uid = user['user_id']
    monkeypatch.setattr(attachment_authorization, 'current_verified_principal', lambda: uid)
    monkeypatch.setattr(keyring_store, 'read_existing_headless_user_key', lambda *args, **kwargs: b'k' * 32)
    monkeypatch.setattr(tool_client_projection, '_enabled', lambda: True)
    monkeypatch.setattr(side_tasks, 'list_open', lambda: [{'owner_user_id': uid, 'title': 'Min opgave', 'status': 'queued', 'prompt': 'MODEL_ONLY_SECRET'}])
    ctx = workspace_context.set_context(workspace_name=user['workspace'], user_id=uid, role='owner')
    scope = set_tool_scope('chat')
    try:
        sid, run_id = chat_sessions.create_chat_session()['id'], 'visible-' + '4' * 32
        with bind_execution('call-4', None, run_id=run_id, session_id=sid, tool_name='list_side_tasks'):
            raw = simple_tools.execute_tool('list_side_tasks', {})
        model_text = json.dumps(raw)
        result = {'tool_name': 'list_side_tasks', 'status': 'ok', 'result': raw,
                  'arguments': {}, 'result_text': model_text, 'call_id': 'call-4'}
        run = SimpleNamespace(run_id=run_id, session_id=sid, user_message='x', autonomous=False, trust_all=False)
        out = {}
        frames = [f async for f in publish_first_pass_results([result], run=run, step_counter=1, out=out)]
        cards = [f for f in frames if f.startswith('event: registered_tool_card\n')]
        assert len(cards) == 1 and 'Min opgave' in cards[0] and 'MODEL_ONLY_SECRET' not in cards[0]
        assert 'MODEL_ONLY_SECRET' in out['resolved_result_texts'][0]
    finally:
        reset_tool_scope(scope)
        workspace_context.reset_context(ctx)


def test_card_delivery_index_is_signed_and_tamper_evident(isolated_runtime, monkeypatch):
    from core.identity import user_db, workspace_context
    from core.services import attachment_authorization, chat_sessions, keyring_store, tool_client_projection
    from core.services.tool_execution_trace import bind_execution
    from core.services.registered_tool_cards import remember_native, lookup_native, seal_delivery, verify_delivery
    from core.tools.tool_scoping import set_tool_scope, reset_tool_scope
    user = user_db.create_user(email='card-index@example.test', name='A', password='password123')
    uid = user['user_id']
    monkeypatch.setattr(attachment_authorization, 'current_verified_principal', lambda: uid)
    monkeypatch.setattr(keyring_store, 'read_existing_headless_user_key', lambda *args, **kwargs: b'k' * 32)
    monkeypatch.setattr(tool_client_projection, '_enabled', lambda: True)
    ctx = workspace_context.set_context(workspace_name=user['workspace'], user_id=uid, role='owner')
    scope = set_tool_scope('chat')
    try:
        sid, run = chat_sessions.create_chat_session()['id'], 'visible-' + '5' * 32
        raw = {'status': 'ok', 'side_tasks': [{'owner_user_id': uid, 'title': 'Min opgave', 'status': 'queued'}]}
        with bind_execution('call-5', None, run_id=run, session_id=sid, tool_name='list_side_tasks'):
            remember_native('list_side_tasks', raw)
        card = lookup_native(session_id=sid, run_id=run, call_id='call-5')
        from core.services.flade_surface_provenance import stream_capability
        wrong_stream = stream_capability.set(object())
        try:
            assert seal_delivery(card, index=2, run_id=run) is None
        finally:
            stream_capability.reset(wrong_stream)
        event = seal_delivery(card, index=2, run_id=run)
        assert seal_delivery(card, index=3, run_id=run) is None
        assert verify_delivery(event, session_id=sid, run_id=run)
        assert not verify_delivery({**event, 'index': 3}, session_id=sid, run_id=run)
        assert not verify_delivery({**event, 'card': {**card, 'text': 'FORGED'}}, session_id=sid, run_id=run)
        assert not verify_delivery(event, session_id=sid, run_id='visible-' + '6' * 32)
    finally:
        reset_tool_scope(scope)
        workspace_context.reset_context(ctx)


@pytest.mark.asyncio
async def test_v2_translator_mints_only_valid_card_delivery(isolated_runtime, monkeypatch):
    import json
    from core.identity import user_db, workspace_context
    from core.services import attachment_authorization, chat_sessions, keyring_store, tool_client_projection
    from core.services.tool_execution_trace import bind_execution
    from core.services.registered_tool_cards import remember_native, lookup_native, verify_delivery
    from core.services.visible_runs_sse_v2 import translate_to_v2
    from core.tools.tool_scoping import set_tool_scope, reset_tool_scope
    user = user_db.create_user(email='card-v2@example.test', name='A', password='password123')
    uid = user['user_id']
    monkeypatch.setattr(attachment_authorization, 'current_verified_principal', lambda: uid)
    monkeypatch.setattr(keyring_store, 'read_existing_headless_user_key', lambda *args, **kwargs: b'k' * 32)
    monkeypatch.setattr(tool_client_projection, '_enabled', lambda: True)
    ctx = workspace_context.set_context(workspace_name=user['workspace'], user_id=uid, role='owner')
    scope = set_tool_scope('chat')
    try:
        sid, run = chat_sessions.create_chat_session()['id'], 'visible-' + '6' * 32
        raw = {'status': 'ok', 'side_tasks': [{'owner_user_id': uid, 'title': 'Min opgave', 'status': 'queued'}]}
        with bind_execution('call-6', None, run_id=run, session_id=sid, tool_name='list_side_tasks'):
            remember_native('list_side_tasks', raw)
        card = lookup_native(session_id=sid, run_id=run, call_id='call-6')
        from core.services.projected_frame_provenance import remember_frame
        actual = remember_frame('event: registered_tool_card\ndata: ' + json.dumps({'card': card}) + '\n\n', run_id=run)
        async def legacy():
            yield str(actual)  # Identical bytes arriving before the real occurrence have no provenance.
            yield actual
            yield actual  # Reusing the object is also rejected.
            yield 'event: registered_tool_card\ndata: ' + json.dumps({'card': {**card, 'text': 'FORGED'}}) + '\n\n'
            yield 'event: done\ndata: {"type":"done", "status":"completed"}\n\n'
        frames = [f async for f in translate_to_v2(legacy(), run_id=run, session_id=sid)]
        events = [json.loads(f.splitlines()[1][6:]) for f in frames if '"kind": "registered_tool_card"' in f]
        assert len(events) == 1 and verify_delivery(events[0]['payload'], session_id=sid, run_id=run)
        from core.services.projected_frame_provenance import verify_frame
        from core.services.flade_surface_provenance import stream_capability
        assert not verify_frame(actual, run_id=run, capability=stream_capability.get())
        assert 'FORGED' not in ''.join(frames)
    finally:
        reset_tool_scope(scope)
        workspace_context.reset_context(ctx)


@pytest.mark.asyncio
async def test_projected_card_event_requires_signed_scope_and_hides_proofs(isolated_runtime, monkeypatch):
    import json
    from core.identity import user_db, workspace_context
    from core.services import attachment_authorization, chat_sessions, keyring_store, tool_client_projection
    from core.services.tool_execution_trace import bind_execution
    from core.services.registered_tool_cards import remember_native, lookup_native, seal_delivery
    from core.services.projected_sse_output import project_sse_stream
    from core.tools.tool_scoping import set_tool_scope, reset_tool_scope
    user = user_db.create_user(email='card-wire@example.test', name='A', password='password123')
    uid = user['user_id']
    monkeypatch.setattr(attachment_authorization, 'current_verified_principal', lambda: uid)
    monkeypatch.setattr(keyring_store, 'read_existing_headless_user_key', lambda *args, **kwargs: b'k' * 32)
    monkeypatch.setattr(tool_client_projection, '_enabled', lambda: True)
    ctx = workspace_context.set_context(workspace_name=user['workspace'], user_id=uid, role='owner')
    scope = set_tool_scope('chat')
    try:
        sid, run = chat_sessions.create_chat_session()['id'], 'visible-' + '7' * 32
        raw = {'status': 'ok', 'side_tasks': [{'owner_user_id': uid, 'title': 'Min opgave', 'status': 'queued', 'prompt': 'NESTED_SECRET'}]}
        with bind_execution('call-7', None, run_id=run, session_id=sid, tool_name='list_side_tasks'):
            remember_native('list_side_tasks', raw)
        card = lookup_native(session_id=sid, run_id=run, call_id='call-7')
        sealed = seal_delivery(card, index=2, run_id=run)
        async def source():
            for payload in (sealed, {**sealed, 'index': 3}):
                yield 'event: system_event\ndata: ' + json.dumps({'type': 'system_event',
                    'kind': 'registered_tool_card', 'payload': payload}) + '\n\n'
        frames = [f async for f in project_sse_stream(source(), trusted_run_id=run, trusted_session_id=sid)]
        assert 'Min opgave' in frames[0] and 'NESTED_SECRET' not in frames[0]
        assert 'proof' not in frames[0] and 'projection_omitted' in frames[1]
        async def foreign_source():
            yield 'event: system_event\ndata: ' + json.dumps({'type': 'system_event',
                'kind': 'registered_tool_card', 'payload': sealed}) + '\n\n'
        foreign = ''.join([f async for f in project_sse_stream(foreign_source(), trusted_run_id=run, trusted_session_id='foreign')])
        assert 'Min opgave' not in foreign
    finally:
        reset_tool_scope(scope)
        workspace_context.reset_context(ctx)
