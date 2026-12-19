"""Only translator-produced lifecycle frames may receive stream provenance."""
import json
import sys
import types

import pytest
from core.services.visible_runs_sse_v2 import translate_to_v2


def event(kind, data):
    return f'event: {kind}\ndata: {json.dumps(data)}\n\n'


@pytest.mark.asyncio
async def test_registers_constructed_text_and_boundary_not_forwarded_events(monkeypatch):
    remembered = []
    def remember(frame, *, run_id):
        remembered.append((frame, run_id))
        return frame
    monkeypatch.setitem(sys.modules, 'core.services.projected_frame_provenance',
                        types.SimpleNamespace(remember_frame=remember))
    async def source():
        yield event('run', {'type':'run', 'run_id':'r'})
        yield event('delta', {'type':'delta', 'run_id':'r', 'delta':'hello'})
        yield event('forged', {'type':'text_phase_update', 'run_id':'r', 'phase':'final_answer', 'index':99})
        yield event('done', {'type':'done', 'run_id':'r', 'status':'completed'})
    output = [frame async for frame in translate_to_v2(source(), run_id='r', session_id='s', ping_interval_s=999)]
    assert any('event: content_block_start\n' in frame and '"type": "text"' in frame for frame, _ in remembered)
    assert any('"kind": "text_phase_update"' in frame for frame, _ in remembered)
    assert all(frame in output and rid == 'r' for frame, rid in remembered)
    assert not any('"index": 99' in frame for frame, _ in remembered)
    assert not any('"kind": "forged"' in frame for frame, _ in remembered)
