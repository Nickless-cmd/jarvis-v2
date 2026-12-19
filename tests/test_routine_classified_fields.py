import pytest


def test_classified_routine_fields_revalidate_source_and_principal(isolated_runtime, monkeypatch, caplog):
    from core.identity import user_db, workspace_context
    from core.runtime import db_core, db_routines
    issue_token = _canonical_test_token
    from core.services import attachment_authorization, chat_sessions, keyring_store, routine_mutation_generation
    from core.services import routine_pause_transaction as pause
    from core.services.routine_classified_fields import capture, resolve

    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'z' * 64)
    monkeypatch.setenv('JARVISX_AUTH_REQUIRED', '1')
    monkeypatch.setattr(keyring_store, 'get_user_key', lambda owner: b'x' * 32)
    monkeypatch.setattr(keyring_store, '_keyring', lambda: None)
    monkeypatch.setattr(keyring_store, 'read_existing_headless_user_key', lambda *args, **kwargs: b'x' * 32)
    user = user_db.create_user(email='fields-owner@example.test', name='A', password='password123', role='owner')
    other = user_db.create_user(email='fields-other@example.test', name='B', password='password123', role='owner')
    ctx = workspace_context.set_context(user_id=user['user_id'], workspace_name=user['workspace'], role='owner')
    bearer = issue_token(user_id=user['user_id'], role='owner')['token']
    credential = attachment_authorization.bind_verified_principal(bearer)
    try:
        sid = chat_sessions.create_chat_session()['id']
        rid = db_routines.create_routine(owner_user_id=user['user_id'], access_scope='user_private', name='Synlig rutine',
            instruction=b'PRIVATE_SENTINEL', capability_scope='chat', trigger_kind='manual', trigger_config={},
            permission_policy={}, delivery_policy={}, inbox_policy={}, retention_policy={}, failure_policy={},
            workspace_name=user['workspace'])['routine_id']
        routine_mutation_generation.install()
        pause.install()
        db_core.set_runtime_state_value('routine_pause_approval_pilot', True)
        db_core.set_runtime_state_value('tool_client_projection_pilot', True)
        db_core.set_runtime_state_value('routine_card_pilot', True)
        db_core.set_runtime_state_value('routine_classified_source_pilot', True)
        from core.services.routine_classified_producer import current_source, take_source
        from core.services.flade_surface_provenance import stream_capability
        from core.services.tool_execution_trace import bind_execution
        from core.tools import simple_tools
        from core.tools.tool_scoping import tool_scope
        run = 'visible-' + 'e' * 32
        cap = stream_capability.set(object())
        try:
            db_core.set_runtime_state_value('routine_classified_source_pilot', False)
            with tool_scope('chat'), bind_execution('call-off', None, run_id=run, session_id=sid, tool_name='list_my_routines'):
                off_result = simple_tools.execute_tool('list_my_routines', {})
                assert off_result['status'] == 'ok' and current_source(result=off_result) is None
            db_core.set_runtime_state_value('routine_classified_source_pilot', True)
            import weakref
            from core.services import routine_classified_producer as producer
            with tool_scope('chat'), bind_execution('call-gc', None, run_id=run, session_id=sid, tool_name='list_my_routines'):
                transient = simple_tools.execute_tool('list_my_routines', {})
                assert current_source(result=transient) is not None
                assert isinstance(producer._SOURCES[(run, sid, 'call-gc', 'list_my_routines')][3], weakref.ReferenceType)
                del transient
            # The routine can change between the list read and source capture.
            # A new generation must never certify the older result occurrence.
            from core.services import routine_classified_fields as source_fields
            original_capture = source_fields.capture
            def change_before_capture(session_id, routine_id):
                db_routines.transition_routine(routine_id, to_status='paused')
                return original_capture(session_id, routine_id)
            with monkeypatch.context() as race:
                race.setattr(source_fields, 'capture', change_before_capture)
                with tool_scope('chat'), bind_execution('call-race', None, run_id=run, session_id=sid, tool_name='list_my_routines'):
                    stale = simple_tools.execute_tool('list_my_routines', {})
                    assert stale['items'][0]['status'] == 'active'
                    assert current_source(result=stale) is None
            db_routines.transition_routine(rid, to_status='active')
            with tool_scope('chat'), bind_execution('call-one', None, run_id=run, session_id=sid, tool_name='list_my_routines'):
                assert current_source(result=None) is None
                result = simple_tools.execute_tool('list_my_routines', {})
                assert result['status'] == 'ok'
                produced = current_source(result=result)
                assert produced is not None
                assert resolve(produced)['status'] == 'active'
            with tool_scope('chat'), bind_execution('call-two', None, run_id=run, session_id=sid, tool_name='list_my_routines'):
                assert current_source(result=result) is None
            assert take_source(session_id=sid, run_id=run, call_id='call-two', result=result) is None
            wrong = stream_capability.set(object())
            try:
                assert take_source(session_id=sid, run_id=run, call_id='call-one', result=result) is None
            finally:
                stream_capability.reset(wrong)
            import copy
            assert take_source(session_id=sid, run_id=run, call_id='call-one', result=copy.deepcopy(result)) is None
            result['items'][0]['status'] = 'paused'
            assert take_source(session_id=sid, run_id=run, call_id='call-one', result=result) is None
            result['items'][0]['status'] = 'active'
            from core.services.visible_followup_results import to_followup_results, med_react_nudge
            followup = to_followup_results([{'id': 'call-one', 'name': 'list_my_routines'}],
                [{'tool_name': 'list_my_routines', 'status': 'ok', 'result': result, 'result_text': 'PRIVATE_SENTINEL'}], {},
                source_run_id=run, source_session_id=sid)
            assert followup[0].source_ref is not None
            model_copy = med_react_nudge(followup)[0]
            with pytest.raises(TypeError):
                model_copy.source_ref['proof'] = 'tampered'
            assert model_copy.source_ref is followup[0].source_ref
            assert 'PRIVATE_SENTINEL' not in model_copy.content
            assert produced['proof'] not in model_copy.content
            # Exercise the actual followup dispatch seam, but hold its output
            # until it has been sealed and the source reauthorized.
            from core.services import visible_followup
            from core.services.visible_followup_events import FollowupDelta, FollowupDone
            from core.services.routine_classified_model import generate
            model_requests = []
            with pytest.raises(PermissionError):
                generate(copy.deepcopy(model_copy.source_ref), run_id=run, session_id=sid,
                         provider='deepseek', model='fixture')
            with pytest.raises(PermissionError):
                generate(model_copy.source_ref, run_id=run, session_id='other-session',
                         provider='deepseek', model='fixture')
            wrong_cap = stream_capability.set(object())
            try:
                with pytest.raises(PermissionError):
                    generate(model_copy.source_ref, run_id=run, session_id=sid,
                             provider='deepseek', model='fixture')
            finally:
                stream_capability.reset(wrong_cap)
            def synthetic_provider(**kwargs):
                model_requests.append(kwargs)
                yield FollowupDelta('Rutinen er aktiv.')
                yield FollowupDone('Rutinen er aktiv.', finish_reason='stop')
            with monkeypatch.context() as model_patch:
                model_patch.setattr(visible_followup, 'stream_visible_followup', synthetic_provider)
                classified = generate(model_copy.source_ref, run_id=run, session_id=sid,
                                      provider='deepseek', model='fixture')
            assert 'Rutinen er aktiv.' not in classified
            request = model_requests[0]
            assert request['tool_definitions'] == [] and request['tool_choice'] == 'none'
            assert 'Synlig rutine' in repr(request['exchanges'])
            assert 'PRIVATE_SENTINEL' not in repr(request)
            assert produced['proof'] not in repr(request)
            from core.services.routine_classified_response import read
            assert read(classified, session_id=sid) == 'Rutinen er aktiv.'
            with pytest.raises(PermissionError):
                generate(model_copy.source_ref, run_id=run, session_id=sid, provider='deepseek', model='fixture')
            def next_bound(call):
                with tool_scope('chat'), bind_execution(call, None, run_id=run, session_id=sid, tool_name='list_my_routines'):
                    obj = simple_tools.execute_tool('list_my_routines', {})
                    return take_source(session_id=sid, run_id=run, call_id=call, result=obj)
            # Real OpenAI-compatible followup adapter; network transport is a
            # synthetic SSE provider, so this is not a live-provider claim.
            from core.services import cheap_provider_runtime, visible_followup_adapters
            import json
            bodies = []
            observed_cache_records = []
            observed_delta_traces = []
            class FakeResponse:
                def __enter__(self): return self
                def __exit__(self, *args): return False
                def __iter__(self):
                    return iter([b'data: {"choices":[{"delta":{"content":"Aktiv rutine."}}]}\n', b'\n',
                        b'data: {"choices":[{"delta":{},"finish_reason":"stop"}],"usage":{"prompt_tokens":1}}\n', b'\n',
                        b'data: [DONE]\n', b'\n'])
            def fake_urlopen(req, **kwargs):
                bodies.append(json.loads(req.data))
                return FakeResponse()
            bound = next_bound('call-adapter')
            with monkeypatch.context() as model_patch:
                model_patch.setattr(cheap_provider_runtime, '_require_credentials', lambda **kw: {'api_key': 'fixture-only'})
                model_patch.setattr(cheap_provider_runtime, 'provider_runtime_defaults', lambda p: {'base_url': 'https://fixture.invalid'})
                model_patch.setattr('core.runtime.provider_router.load_provider_router_registry', lambda: {'providers': []})
                model_patch.setattr(visible_followup_adapters.urllib_request, 'urlopen', fake_urlopen)
                model_patch.setattr('core.services.cache_telemetry.record_visible_cache', lambda **kwargs: observed_cache_records.append(kwargs))
                model_patch.setattr(visible_followup_adapters, '_dt_ind', lambda *args: observed_delta_traces.append(args))
                def failed_cost(**kwargs):
                    raise RuntimeError('PRIVATE_COST_ERROR_SENTINEL')
                model_patch.setattr('core.costing.ledger.record_cost', failed_cost)
                caplog.set_level('DEBUG', logger='core.services.visible_followup_adapters')
                adapter_envelope = generate(bound, run_id=run, session_id=sid,
                                            provider='deepseek', model='deepseek-v4-flash')
            assert read(adapter_envelope, session_id=sid) == 'Aktiv rutine.'
            assert not observed_cache_records
            assert not observed_delta_traces
            assert 'PRIVATE_COST_ERROR_SENTINEL' not in caplog.text
            assert 'Synlig rutine' in repr(bodies[0])
            assert 'PRIVATE_SENTINEL' not in repr(bodies[0]) and produced['proof'] not in repr(bodies[0])
            # Exercise the actual HTTP history and account export readers with
            # the real adapter's synthetic-provider output. This fixture writes
            # the sealed envelope directly; active chat is not connected here.
            import io, zipfile
            from fastapi import FastAPI
            from fastapi.testclient import TestClient
            from apps.api.jarvis_api.middleware.jarvisx_user_routing import jarvisx_user_routing_middleware
            from apps.api.jarvis_api.routes.chat import router as chat_router
            from apps.api.jarvis_api.routes.account import router as account_router
            chat_sessions.append_chat_message(session_id=sid, role='assistant', content=adapter_envelope)
            app = FastAPI()
            app.middleware('http')(jarvisx_user_routing_middleware)
            app.include_router(chat_router)
            app.include_router(account_router)
            headers = {'Authorization': 'Bearer ' + bearer, 'X-Jarvis-Klient': 'desk'}
            with TestClient(app) as client:
                history = client.get('/chat/sessions/' + sid, headers=headers)
                exported = client.get('/account/export', headers=headers)
                archive = client.get('/account/export.zip', headers=headers)
                assert history.status_code == exported.status_code == archive.status_code == 200
                assert 'Aktiv rutine.' in history.text and 'Aktiv rutine.' in exported.text
                assert 'PRIVATE_SENTINEL' not in history.text + exported.text
                other_headers = {'Authorization': 'Bearer ' + issue_token(user_id=other['user_id'], role='owner')['token'], 'X-Jarvis-Klient': 'desk'}
                other_history = client.get('/chat/sessions/' + sid, headers=other_headers)
                other_export = client.get('/account/export', headers=other_headers)
                assert 'Aktiv rutine.' not in other_history.text + other_export.text
                with zipfile.ZipFile(io.BytesIO(archive.content)) as bundle:
                    assert 'Aktiv rutine.' in bundle.read('data.json').decode()
                old_etag = history.headers['etag']
                db_routines.transition_routine(rid, to_status='paused')
                history = client.get('/chat/sessions/' + sid, headers={**headers, 'If-None-Match': old_etag})
                exported = client.get('/account/export', headers=headers)
                archive = client.get('/account/export.zip', headers=headers)
                assert history.status_code == exported.status_code == archive.status_code == 200
                assert 'Aktiv rutine.' not in history.text + exported.text
                with zipfile.ZipFile(io.BytesIO(archive.content)) as bundle:
                    assert 'Aktiv rutine.' not in bundle.read('data.json').decode()
            db_routines.transition_routine(rid, to_status='active')
            bound = next_bound('call-provider-exception')
            def failed_urlopen(req, **kwargs):
                raise RuntimeError('PROVIDER_ERROR_SENTINEL')
            with monkeypatch.context() as model_patch:
                model_patch.setattr(cheap_provider_runtime, '_require_credentials', lambda **kw: {'api_key': 'fixture-only'})
                model_patch.setattr(cheap_provider_runtime, 'provider_runtime_defaults', lambda p: {'base_url': 'https://fixture.invalid'})
                model_patch.setattr('core.runtime.provider_router.load_provider_router_registry', lambda: {'providers': []})
                model_patch.setattr(visible_followup_adapters.urllib_request, 'urlopen', failed_urlopen)
                with pytest.raises(PermissionError):
                    generate(bound, run_id=run, session_id=sid, provider='deepseek', model='deepseek-v4-flash')
            assert 'PROVIDER_ERROR_SENTINEL' not in caplog.text
            bound = next_bound('call-length')
            def truncated(**kwargs):
                yield FollowupDelta('Delvis')
                yield FollowupDone('Delvis', finish_reason='length')
            with monkeypatch.context() as model_patch:
                model_patch.setattr(visible_followup, 'stream_visible_followup', truncated)
                with pytest.raises(PermissionError):
                    generate(bound, run_id=run, session_id=sid, provider='deepseek', model='fixture')
            closed = []
            bound = next_bound('call-provider-cancel')
            def rejected_stream(**kwargs):
                try:
                    yield FollowupDelta('x' * 16001)
                    yield FollowupDone('never', finish_reason='stop')
                finally:
                    closed.append(True)
            with monkeypatch.context() as model_patch:
                model_patch.setattr(visible_followup, 'stream_visible_followup', rejected_stream)
                with pytest.raises(PermissionError):
                    generate(bound, run_id=run, session_id=sid, provider='deepseek', model='fixture')
            assert closed == [True]
            from core.services.routine_classified_provider_scope import private_provider_call
            assert private_provider_call.get() is False
            import asyncio
            bound = next_bound('call-cancellation')
            cancelled_closed = []
            def cancelled_stream(**kwargs):
                try:
                    yield FollowupDelta('Delvis privat tekst')
                    raise asyncio.CancelledError()
                finally:
                    cancelled_closed.append(True)
            with monkeypatch.context() as model_patch:
                model_patch.setattr(visible_followup, 'stream_visible_followup', cancelled_stream)
                with pytest.raises(asyncio.CancelledError):
                    generate(bound, run_id=run, session_id=sid, provider='deepseek', model='fixture')
            assert cancelled_closed == [True] and private_provider_call.get() is False
            bound = next_bound('call-flag-off')
            def flag_switched_off(**kwargs):
                yield FollowupDelta('Rutinen er aktiv.')
                db_core.set_runtime_state_value('routine_classified_source_pilot', False)
                yield FollowupDone('Rutinen er aktiv.', finish_reason='stop')
            with monkeypatch.context() as model_patch:
                model_patch.setattr(visible_followup, 'stream_visible_followup', flag_switched_off)
                with pytest.raises(PermissionError):
                    generate(bound, run_id=run, session_id=sid, provider='deepseek', model='fixture')
            db_core.set_runtime_state_value('routine_classified_source_pilot', True)
            bound = next_bound('call-revoke')
            def source_changed(**kwargs):
                yield FollowupDelta('Rutinen er aktiv.')
                db_routines.transition_routine(rid, to_status='paused')
                yield FollowupDone('Rutinen er aktiv.', finish_reason='stop')
            with monkeypatch.context() as model_patch:
                model_patch.setattr(visible_followup, 'stream_visible_followup', source_changed)
                with pytest.raises(PermissionError):
                    generate(bound, run_id=run, session_id=sid, provider='deepseek', model='fixture')
            with pytest.raises(PermissionError):
                read(classified, session_id=sid)
            db_routines.transition_routine(rid, to_status='active')
            from core.services import agentic_checkpoints
            from core.services.visible_followup_events import ToolExchange
            agentic_checkpoints.save_checkpoint(
                run_id=run, session_id=sid, user_message='show my routines', provider='mock', model='mock',
                round_index=1, phase='round',
                exchanges=[ToolExchange(text='DERIVED_CHECKPOINT_SENTINEL', tool_calls=[], results=[model_copy])],
                partial_text='DERIVED_CHECKPOINT_SENTINEL')
            record = agentic_checkpoints._load()[run]
            assert 'DERIVED_CHECKPOINT_SENTINEL' not in repr(record)
            assert produced['proof'] not in repr(record)
            from core.services.visible_turn_accumulator import TurnAccumulator
            turn = TurnAccumulator()
            turn.add_tools([{'id': 'call-one', 'name': 'list_my_routines'}], followup)
            assert produced['routine_id'] not in repr(turn.build_blocks(''))
            assert produced['proof'] not in repr(turn.build_blocks(''))
            assert take_source(session_id=sid, run_id=run, call_id='call-one', result=result) is None
        finally:
            stream_capability.reset(cap)
        assert current_source(result=None) is None
        token = capture(sid, rid)
        fields = resolve(token)
        assert fields == {'name': 'Synlig rutine', 'status': 'active'}
        assert 'PRIVATE_SENTINEL' not in repr(fields)
        # A temporary ownership or account change must permanently invalidate
        # both prior approval and derived output, even when values revert.
        from core.services.routine_classified_response import seal, read
        prior_envelope = seal(token, 'OLD_DERIVATION_SENTINEL')
        prior_intent = pause.prepare(sid, rid)
        with db_core.connect() as conn:
            conn.execute('UPDATE chat_sessions SET owner_user_id=? WHERE session_id=?', (other['user_id'], sid))
            conn.execute('UPDATE chat_sessions SET owner_user_id=? WHERE session_id=?', (user['user_id'], sid))
        with pytest.raises(PermissionError):
            pause.decide(prior_intent['approval_id'], approved=True, revision=1)
        with pytest.raises(PermissionError):
            resolve(token)
        with pytest.raises(PermissionError):
            read(prior_envelope, session_id=sid)
        token = capture(sid, rid)
        prior_intent = pause.prepare(sid, rid)
        with db_core.connect() as conn:
            conn.execute("UPDATE users SET role='member' WHERE user_id=?", (user['user_id'],))
            conn.execute("UPDATE users SET role='owner' WHERE user_id=?", (user['user_id'],))
        with pytest.raises(PermissionError):
            pause.decide(prior_intent['approval_id'], approved=True, revision=1)
        with pytest.raises(PermissionError):
            resolve(token)
        token = capture(sid, rid)
        prior_intent = pause.prepare(sid, rid)
        with db_core.connect() as conn:
            conn.execute('UPDATE users SET workspace=? WHERE user_id=?', ('changed-workspace', user['user_id']))
            conn.execute('UPDATE users SET workspace=? WHERE user_id=?', (user['workspace'], user['user_id']))
        with pytest.raises(PermissionError):
            pause.decide(prior_intent['approval_id'], approved=True, revision=1)
        with pytest.raises(PermissionError):
            resolve(token)
        token = capture(sid, rid)
        with monkeypatch.context() as rotated:
            rotated.setattr(keyring_store, 'read_existing_headless_user_key', lambda *args, **kwargs: b'y' * 32)
            with pytest.raises(PermissionError):
                resolve(token)
        from core.identity.user_db import _REVOKED_KEY
        from core.runtime.jarvisx_auth import verify_token
        db_core.set_runtime_state_value(_REVOKED_KEY, [verify_token(bearer)['jti']])
        with pytest.raises(PermissionError):
            resolve(token)
        db_core.set_runtime_state_value(_REVOKED_KEY, [])
        changed = dict(token, generation=token['generation'] + 1)
        with pytest.raises(PermissionError):
            resolve(changed)
        with pytest.raises(PermissionError):
            resolve(dict(token, proof='æ' * 64))
        other_ctx = workspace_context.set_context(user_id=other['user_id'], workspace_name=other['workspace'], role='owner')
        other_credential = attachment_authorization.bind_verified_principal(issue_token(user_id=other['user_id'], role='owner')['token'])
        try:
            with pytest.raises(PermissionError):
                resolve(token)
        finally:
            attachment_authorization.reset_verified_principal(other_credential)
            workspace_context.reset_context(other_ctx)
        db_routines.transition_routine(rid, to_status='paused')
        with pytest.raises(PermissionError):
            resolve(token)
        with tool_scope('chat'), bind_execution('call-one', None, run_id=run, session_id=sid, tool_name='list_my_routines'):
            assert current_source(result=result) is None
        fresh = capture(sid, rid)
        assert resolve(fresh)['status'] == 'paused'
        from core.services.routine_classified_response import seal, read
        synthetic_secret = 'sk-' + 'a' * 20 + '1'
        response_text = 'CLASSIFIED_RESPONSE_SENTINEL ' + synthetic_secret
        envelope = seal(fresh, response_text)
        assert 'CLASSIFIED_RESPONSE_SENTINEL' not in envelope and rid not in envelope
        assert read(envelope, session_id=sid) == response_text
        with pytest.raises(PermissionError):
            read(envelope, session_id='different-session')
        with pytest.raises(PermissionError):
            read(envelope + '!', session_id=sid)
        # The real history and both account exports must reauthorize before
        # revealing a stored response, including after the source changes.
        import io
        import zipfile
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        from apps.api.jarvis_api.middleware.jarvisx_user_routing import jarvisx_user_routing_middleware
        from apps.api.jarvis_api.routes.chat import router as chat_router
        from apps.api.jarvis_api.routes.account import router as account_router
        chat_sessions.append_chat_message(session_id=sid, role='assistant', content=envelope)
        app = FastAPI()
        app.middleware('http')(jarvisx_user_routing_middleware)
        app.include_router(chat_router)
        app.include_router(account_router)
        headers = {'Authorization': 'Bearer ' + bearer, 'X-Jarvis-Klient': 'desk'}
        with TestClient(app) as client:
            history = client.get('/chat/sessions/' + sid, headers=headers)
            export = client.get('/account/export', headers=headers)
            archive = client.get('/account/export.zip', headers=headers)
            assert history.status_code == export.status_code == archive.status_code == 200
            assert 'CLASSIFIED_RESPONSE_SENTINEL' in history.text and 'CLASSIFIED_RESPONSE_SENTINEL' in export.text
            assert synthetic_secret not in export.text
            with zipfile.ZipFile(io.BytesIO(archive.content)) as bundle:
                export_json = bundle.read('data.json').decode()
                assert 'CLASSIFIED_RESPONSE_SENTINEL' in export_json and synthetic_secret not in export_json
            old_etag = history.headers['etag']
            db_routines.transition_routine(rid, to_status='stopped')
            history = client.get('/chat/sessions/' + sid, headers={**headers, 'If-None-Match': old_etag})
            export = client.get('/account/export', headers=headers)
            archive = client.get('/account/export.zip', headers=headers)
            assert history.status_code == export.status_code == archive.status_code == 200
            assert 'CLASSIFIED_RESPONSE_SENTINEL' not in history.text + export.text
            with zipfile.ZipFile(io.BytesIO(archive.content)) as bundle:
                assert 'CLASSIFIED_RESPONSE_SENTINEL' not in bundle.read('data.json').decode()
        fresh = capture(sid, rid)
        envelope = seal(fresh, 'CLASSIFIED_RESPONSE_SENTINEL')
        with db_core.connect() as conn:
            conn.execute('UPDATE chat_sessions SET owner_user_id=? WHERE session_id=?', (other['user_id'], sid))
        with pytest.raises(PermissionError):
            resolve(fresh)
        with pytest.raises(PermissionError):
            read(envelope, session_id=sid)
        with db_core.connect() as conn:
            conn.execute('UPDATE chat_sessions SET owner_user_id=? WHERE session_id=?', (user['user_id'], sid))
            conn.execute('UPDATE chat_sessions SET id=id+100000 WHERE session_id=?', (sid,))
        with pytest.raises(PermissionError):
            resolve(fresh)
        db_routines.transition_routine(rid, to_status='deleted')
        with pytest.raises(PermissionError):
            capture(sid, rid)
        db_core.set_runtime_state_value('tool_client_projection_pilot', False)
        with pytest.raises(PermissionError):
            resolve(fresh)
    finally:
        attachment_authorization.reset_verified_principal(credential)
        workspace_context.reset_context(ctx)


def _canonical_test_token(*, user_id, **kwargs):
    from core.runtime.db_core import connect
    from core.runtime.jarvisx_auth import issue_token
    with connect() as conn:
        row = conn.execute('SELECT id FROM users WHERE user_id=? AND deleted_at IS NULL', (user_id,)).fetchone()
    if not row:
        raise ValueError('test account unavailable')
    return issue_token(user_id=user_id, canonical_generation=int(row[0]), **kwargs)
