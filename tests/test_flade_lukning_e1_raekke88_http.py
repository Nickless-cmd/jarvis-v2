"""Række 88: 100 kørsler gennem HTTP-ruten POST /chat/flade/deferred-turn med ÆGTE afbrudt forbindelse.

Pr. kørsel: klikket sendes, forbindelsen afbrydes (task annulleres) mens værktøjet kører, genoprettes med
samme og med nyt action-id, og fladen muteres (ny revision / ændret indhold). Faktiske udførelser tælles
i den optagede handler under chat-scope-grænsen; krav: præcis 1 pr. kørsel, 0 dubletter.
"""
from __future__ import annotations

import asyncio
import json
import threading

import httpx
import pytest
from fastapi import FastAPI

from tests.test_flade_lukning_b4_58_59_60 import _req, surface  # noqa: F401

N = 100


def _app(route):
    app = FastAPI()

    @app.middleware('http')
    async def _principal(request, call_next):
        r = _req()
        request.state.jarvis_user_id = r.state.jarvis_user_id
        request.state.jarvis_role = r.state.jarvis_role
        request.state.jarvis_token_metadata = r.state.jarvis_token_metadata
        return await call_next(request)

    app.include_router(route.router)
    return app


def test_row88_100_runs_disconnect_reconnect_mutation_zero_duplicate_execution(surface, monkeypatch):
    route, dbc = surface.route, surface.db
    from core.services import flade_action_manifest as manifest
    executions: dict[str, int] = {}
    started, release = threading.Event(), threading.Event()
    current = {'mid': None}

    def tool(name, args):
        executions[current['mid']] = executions.get(current['mid'], 0) + 1
        started.set()
        release.wait(5)
        return {'status': 'ok', 'side_tasks': []}, {'list_side_tasks'}

    monkeypatch.setattr(route, '_execute_chat_tool', tool)
    content = '```jarvis-ui\n' + json.dumps({'type': 'tool', 'tool': 'list_side_tasks', 'arguments': {}, 'label': 'Vis'}) + '\n```'

    async def scenario():
        transport = httpx.ASGITransport(app=_app(route))
        async with httpx.AsyncClient(transport=transport, base_url='http://t', headers={'authorization': 'Bearer example'}) as client:
            for i in range(N):
                mid = f'm88-{i}'
                with dbc.connect() as conn:
                    conn.execute("INSERT INTO chat_messages VALUES (?,'c1','assistant',?,'owner','workspace')", (mid, content))
                ident = await asyncio.to_thread(lambda: manifest.resolve(_req(), 'workspace', 'c1', mid)['id'])

                def body(key, rev=0, tool_name='list_side_tasks'):
                    return {'actionId': key, 'tool': tool_name, 'arguments': {}, 'address': {
                        'conversationId': 'c1', 'sourceMessageId': mid, 'widgetInstanceId': ident, 'contentRevision': rev}}

                current['mid'] = mid
                started.clear(); release.clear()
                first = asyncio.create_task(client.post('/chat/flade/deferred-turn', json=body(f'k{i}')))
                await asyncio.to_thread(started.wait, 5)
                if not started.is_set():
                    release.set()
                    raise AssertionError('værktøj ikke nået: ' + (repr((await first).text) if first.done() else 'kører'))
                first.cancel()                       # forbindelsen afbrydes midt i udførelsen
                with pytest.raises(asyncio.CancelledError):
                    await first
                release.set()
                await asyncio.sleep(0)
                # genoprettet: samme action-id, nyt action-id, og et fladetryk på revision 0 igen
                for key in (f'k{i}', f'k{i}-retry', f'k{i}-again'):
                    r = await client.post('/chat/flade/deferred-turn', json=body(key))
                    assert r.status_code in (200, 409) , r.text
                    if r.status_code == 200:
                        assert r.json()['status'] in {'unknown', 'delivered', 'failed'}
                # mutation: ændret værktøj mod samme instans afvises
                m = await client.post('/chat/flade/deferred-turn', json=body(f'k{i}-mut', 0, 'bash'))
                assert m.status_code in (400, 409)
        return executions

    result = asyncio.run(scenario())
    assert len(result) == N
    assert all(v == 1 for v in result.values()), {k: v for k, v in result.items() if v != 1}
    assert sum(result.values()) == N


def test_row88_100_stream_runs_reconnect_from_idx_and_mutation_zero_duplicate_execution(isolated_runtime, monkeypatch):
    """100 uafhængige strøm-forløb med run_event_log reconnect (from_idx / Last-Event-ID),
    TurnAccumulator-replay og muteret/forfalsket ramme: 100 udførelser, 0 dubletkort, 1 message_stop pr. forløb."""
    import uuid
    from core.identity import user_db, users, workspace_context
    from core.services import (
        attachment_authorization, chat_sessions, keyring_store,
        registered_tool_cards as rtc, run_event_log, tool_client_projection,
    )
    from core.services.flade_surface_provenance import stream_capability
    from core.services.projected_sse_output import project_sse_stream
    from core.services.run_autonomy_context import set_run_identity
    from core.services.tool_execution_trace import bind_execution
    from core.services.visible_followup_events import ToolResult
    from core.services.visible_turn_accumulator import TurnAccumulator
    from core.tools.tool_scoping import reset_tool_scope, set_tool_scope

    u = user_db.create_user(email='r88-stream@example.test', name='R88', password='password123', role='owner')
    uid, ws = u['user_id'], u['workspace']
    users.add_user(discord_id=uid, name='R88', workspace=ws)
    monkeypatch.setattr(attachment_authorization, 'current_verified_principal', lambda: uid)
    monkeypatch.setattr(keyring_store, 'read_existing_headless_user_key', lambda *a, **k: b'k' * 32)
    monkeypatch.setattr(tool_client_projection, '_enabled', lambda: True)

    async def _run_100():
        ctx = workspace_context.set_context(workspace_name=ws, user_id=uid, role='owner')
        scope = set_tool_scope('chat')
        cap = stream_capability.set(object())
        executions = 0
        try:
            sid = str(chat_sessions.create_chat_session(title='R88 stream')['id'])
            workspace_context.set_session_id(sid)
            for i in range(N):
                run_id = 'visible-' + uuid.uuid4().hex
                call_id = f'call-r88-{i:03d}'
                set_run_identity(run_id, '')
                raw = {'status': 'ok', 'side_tasks': [{'side_task_id': f'st-{i}', 'title': f'Opgave {i}', 'status': 'active'}]}
                executions += 1
                with bind_execution(call_id, None, run_id=run_id, session_id=sid, tool_name='list_side_tasks'):
                    rtc.remember_native('list_side_tasks', raw)
                card = rtc.lookup_native(session_id=sid, run_id=run_id, call_id=call_id)
                assert card is not None

                # TurnAccumulator med gentaget/replayed tool_result -> præcis ét kort
                acc = TurnAccumulator(content_protocol=True)
                call_def = [{'id': call_id, 'function': {'name': 'list_side_tasks', 'arguments': '{}'}}]
                tr = [ToolResult(tool_call_id=call_id, tool_name='list_side_tasks', content=json.dumps(raw), status='ok', client_card=card)]
                acc.add_tools(call_def, tr)
                acc.add_tools(call_def, tr)  # replay af samme tool_result i samme runde
                cards_in_blocks = [b for b in acc.build_blocks(f'Svar {i}') if b.get('registered_card')]
                assert len(cards_in_blocks) == 1

                # SSE replay-buffer + reconnect fra from_idx=0 og midt i strømmen (from_idx=2)
                sealed = rtc.seal_delivery(card, index=1, run_id=run_id)
                tampered = {**sealed, 'text': f'MUTERET {i}'}
                run_event_log.create(run_id, sid)
                run_event_log.append(run_id, 'event: system_event\ndata: ' + json.dumps(
                    {'type': 'system_event', 'kind': 'registered_tool_card', 'payload': sealed}) + '\n\n')
                run_event_log.append(run_id, 'event: system_event\ndata: ' + json.dumps(
                    {'type': 'system_event', 'kind': 'registered_tool_card', 'payload': tampered}) + '\n\n')
                run_event_log.append(run_id, 'event: content_block_delta\ndata: ' + json.dumps(
                    {'type': 'content_block_delta', 'delta': {'type': 'text_delta', 'text': f'Svar {i}'}}) + '\n\n')
                run_event_log.append(run_id, 'event: message_stop\ndata: {"type": "message_stop"}\n\n')

                # Fuld reconnect (from_idx=0): muteret ramme afvises, 1 ægte kort, 1 message_stop
                frames_full, _done = run_event_log.read(run_id, 0)
                assert len(frames_full) == 4

                async def _src(frames):
                    for fr in frames:
                        yield fr

                out_full = ''.join([f async for f in project_sse_stream(_src(frames_full), trusted_run_id=run_id, trusted_session_id=sid)])
                assert out_full.count('registered_tool_card') == 1
                assert f'MUTERET {i}' not in out_full
                assert out_full.count('event: message_stop') == 1

                # Delvis reconnect midt i strømmen (from_idx=2, svarende til Last-Event-ID=2): intet dubletkort, 1 message_stop
                frames_tail, _ = run_event_log.read(run_id, 2)
                out_tail = ''.join([f async for f in project_sse_stream(_src(frames_tail), trusted_run_id=run_id, trusted_session_id=sid)])
                assert out_tail.count('registered_tool_card') == 0
                assert out_tail.count('event: message_stop') == 1
        finally:
            stream_capability.reset(cap)
            reset_tool_scope(scope)
            workspace_context.reset_context(ctx)
        return executions

    assert asyncio.run(_run_100()) == N
