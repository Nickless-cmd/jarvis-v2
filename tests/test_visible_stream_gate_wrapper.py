from __future__ import annotations

import asyncio


def test_gate_omslutter_hele_streamens_levetid(monkeypatch):
    from core.services import visible_stream_gate
    from core.services.visible_stream_gate_wrapper import gate_visible_stream

    haendelser: list[str] = []
    monkeypatch.setattr(
        visible_stream_gate, "enter_visible_stream",
        lambda: haendelser.append("enter"),
    )
    monkeypatch.setattr(
        visible_stream_gate, "exit_visible_stream",
        lambda: haendelser.append("exit"),
    )

    async def kilde():
        haendelser.append("yield")
        yield "frame"

    async def koer():
        return [frame async for frame in gate_visible_stream(kilde())]

    assert asyncio.run(koer()) == ["frame"]
    assert haendelser == ["enter", "yield", "exit"]


def test_runtime_stream_identity_rejects_wrong_scope_and_forged_generator():
    from core.services import visible_runs as vr
    from core.services.visible_stream_gate_wrapper import gate_visible_stream, verified_stream_run
    run = vr.VisibleRun(run_id='visible-' + 'a' * 32, session_id='session', user_id='owner',
                        lane='primary', provider='test', model='test', user_message='hello')
    stream = gate_visible_stream(vr._stream_visible_run(run))
    assert verified_stream_run(stream, session_id='session', principal='owner') == run.run_id
    assert not verified_stream_run(stream, session_id='other', principal='owner')
    assert not verified_stream_run(stream, session_id='session', principal='other')
    assert not verified_stream_run(stream, session_id='session', principal='')
    async def fake():
        yield 'event: message_start\ndata: {"id":"visible-' + 'a' * 32 + '"}\n\n'
    assert not verified_stream_run(gate_visible_stream(fake()), session_id='session', principal='owner')
