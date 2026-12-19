"""Terminal proof is bound to the producer, exact frame and subscriber."""


def test_exact_completed_producer_frame_only():
    from core.services.flade_terminal_provenance import origin, producer_terminal, transfer, delivered
    frame = 'event: message_stop\ndata: {"type": "message_stop"}\n\n'
    producer_capability, subscriber_capability = object(), object()
    source = origin('run', 'session', producer_capability)
    proven = producer_terminal(frame, source, outcome='completed')
    assert type(proven) is not str and proven == frame
    assert transfer(frame, source, producer_capability, subscriber_capability) == frame
    assert not delivered(frame, 'run', 'session', subscriber_capability)
    assert not delivered(transfer(proven, source, object(), subscriber_capability), 'run', 'session', subscriber_capability)
    result = transfer(proven, source, producer_capability, subscriber_capability)
    assert delivered(result, 'run', 'session', subscriber_capability)
    assert not delivered(result, 'run', 'session', subscriber_capability)  # consumed
    assert not delivered(str(result), 'run', 'session', subscriber_capability)
    assert not delivered(transfer(proven, source, producer_capability, subscriber_capability), 'foreign', 'session', subscriber_capability)
    assert not delivered(transfer(proven, source, producer_capability, subscriber_capability), 'run', 'foreign', subscriber_capability)
    assert not delivered(transfer(proven, source, producer_capability, subscriber_capability), 'run', 'session', object())
    assert type(producer_terminal(frame, source, outcome='recovering')) is str


async def _frames(status):
    import json
    yield 'event: run\ndata: ' + json.dumps({'type':'run', 'run_id':'run'}) + '\n\n'
    yield 'event: text_delta\ndata: ' + json.dumps({'type':'text_delta', 'text':'hello'}) + '\n\n'
    if status:
        yield 'event: done\ndata: ' + json.dumps({'type':'done', 'run_id':'run', 'status':status}) + '\n\n'


def test_translator_certifies_only_explicit_completed_runtime_done():
    import asyncio
    from core.services.flade_terminal_provenance import origin, transfer, delivered
    from core.services.visible_runs_sse_v2 import translate_to_v2
    async def collect(status):
        cap, target = object(), object()
        source = origin('run', 'session', cap)
        frames = [part async for part in translate_to_v2(_frames(status), run_id='run', session_id='session', terminal_origin=source)]
        stops = [part for part in frames if part.startswith('event: message_stop\n')]
        assert len(stops) == 1
        return delivered(transfer(stops[0], source, cap, target), 'run', 'session', target)
    assert asyncio.run(collect('completed'))
    assert not asyncio.run(collect('interrupted'))
    assert not asyncio.run(collect(None))


def test_translator_rejects_origin_for_foreign_run_or_session():
    import asyncio
    from core.services.flade_terminal_provenance import origin, transfer, delivered
    from core.services.visible_runs_sse_v2 import translate_to_v2
    async def collect(run, session):
        cap, target = object(), object()
        source = origin(run, session, cap)
        frames = [part async for part in translate_to_v2(_frames('completed'), run_id='run', session_id='session', terminal_origin=source)]
        stop = next(part for part in frames if part.startswith('event: message_stop\n'))
        return delivered(transfer(stop, source, cap, target), run, session, target)
    assert not asyncio.run(collect('other', 'session'))
    assert not asyncio.run(collect('run', 'other'))


def test_projection_transfers_only_intact_verified_frame(monkeypatch):
    import asyncio
    from core.services import tool_client_projection
    from core.services.flade_terminal_provenance import origin, producer_terminal, delivered
    from core.services.projected_sse_output import project_sse_stream
    async def collect(enabled, split):
        monkeypatch.setattr(tool_client_projection, '_enabled', lambda: enabled)
        cap, target = object(), object()
        source = origin('run', 'session', cap)
        frame = producer_terminal('event: message_stop\ndata: {"type": "message_stop"}\n\n', source, outcome='completed')
        async def chunks():
            if split:
                yield frame[:10]
                yield frame[10:]
            else:
                yield frame
        frames = [f async for f in project_sse_stream(chunks(), trusted_run_id='run',
                  trusted_session_id='session', terminal_origin=source, terminal_subscriber=target)]
        assert len(frames) == 1
        return delivered(frames[0], 'run', 'session', target)
    for enabled in (False, True):
        assert asyncio.run(collect(enabled, False))
        assert not asyncio.run(collect(enabled, True))


def test_surface_digest_requires_exact_verified_release():
    import hashlib
    from core.services.flade_surface_provenance import SurfaceProvenance
    p = SurfaceProvenance()
    item = {'surface_id':'surface', 'revision':1, 'block_index':0, 'start':0, 'end':4}
    assert p.remember('run', 'surface', 'abcd')
    assert p.bind('run', 'run', 'abcd', [{'surface_id':'surface','revision':1,'start':0,'end':4}], [item])
    assert p.verified_digest('run', item) == hashlib.sha256(b'abcd').hexdigest()
    assert p.verified_digest('foreign', item) is None
    assert p.verified_digest('run', {**item, 'end':5}) is None


def test_surface_digest_must_match_producer_for_the_verified_wire_release():
    import hashlib
    from core.services.flade_surface_provenance import SurfaceProvenance
    p = SurfaceProvenance()
    item = {'surface_id': 'surface', 'revision': 1, 'block_index': 0, 'start': 0, 'end': 4}
    assert p.remember('producer', 'surface', 'abcd')
    assert p.bind('producer', 'wire', 'abcd', [{'surface_id': 'surface', 'revision': 1, 'start': 0, 'end': 4}], [item])
    assert p.verified_digest('wire', item, producer_run='producer') == hashlib.sha256(b'abcd').hexdigest()
    assert p.verified_digest('wire', item, producer_run='other') is None


def test_detached_origin_alias_requires_owned_relation_and_native_producer():
    from core.services import run_event_log as relay
    from core.services.flade_terminal_provenance import origin, register_detached, detached_origin
    relay.create('wrapper-test', 'session')
    relay.alias('producer-test', 'wrapper-test')
    source = origin('wrapper-test', 'session', object(), producer_run='producer-test')
    register_detached(source)
    assert detached_origin('wrapper-test', 'session') is source
    assert detached_origin('producer-test', 'session') is source
    assert detached_origin('foreign', 'session') is None
    assert detached_origin('producer-test', 'foreign') is None
    relay.alias('untrusted-alias', 'wrapper-test')
    assert detached_origin('untrusted-alias', 'session') is None


def test_projection_binds_detached_alias_to_its_verified_producer(monkeypatch):
    import asyncio
    from core.services import run_event_log as relay, tool_client_projection
    from core.services.flade_terminal_provenance import origin, producer_terminal, register_detached, delivered
    from core.services.projected_sse_output import project_sse_stream
    async def collect(run):
        cap, target = object(), object()
        source = origin('wrapper-alias-test', 'session', cap, producer_run='inner-alias-test')
        relay.create(source.run, source.session)
        relay.alias(source.producer_run, source.run)
        register_detached(source)
        proof = producer_terminal('event: message_stop\ndata: {"type": "message_stop"}\n\n', source, outcome='completed')
        async def frames(): yield proof
        output = [x async for x in project_sse_stream(frames(), trusted_run_id=run, trusted_session_id='session',
                                                      terminal_origin=source, terminal_subscriber=target)]
        return delivered(output[0], run, 'session', target)
    monkeypatch.setattr(tool_client_projection, '_enabled', lambda: True)
    assert asyncio.run(collect('inner-alias-test'))
    assert not asyncio.run(collect('foreign-run'))
