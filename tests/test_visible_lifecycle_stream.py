"""Exercise the actual relay with incremental, paused runtime sequences."""
import asyncio
import json

import pytest

from core.services.visible_run_wire import _sse, round_complete
from core.services.visible_runs_sse_v2 import translate_to_v2


def parse(frame):
    lines = frame.splitlines()
    return lines[0][7:], json.loads(lines[1][6:])


@pytest.mark.asyncio
async def test_explicit_phase_preserves_chunk_order_and_split_echo_filtering():
    async def runtime():
        for text in ("First.\n[", "bash]: internal output\n", "Second."):
            yield _sse("delta", {"run_id": "r", "phase": "commentary", "delta": text})
        yield _sse("done", {"run_id": "r", "status": "completed"})

    frames = [parse(frame) async for frame in translate_to_v2(
        runtime(), run_id="r", session_id="s", ping_interval_s=999)]
    text = "".join(data["delta"]["text"] for kind, data in frames
                   if kind == "content_block_delta" and data["delta"].get("type") == "text_delta")
    assert text == "First.\nSecond."


@pytest.mark.asyncio
async def test_round_partial_and_terminal_boundaries_stream_before_source_completion():
    release = asyncio.Event()
    received = []

    async def runtime():
        yield _sse("run", {"run_id": "r"})
        for number in range(2):
            tid = f"tool-{number}"
            yield _sse("working_step", {"run_id": "r", "tool_id": tid, "tool": "bash",
                "er_vaerktoej": True, "status": "running", "action": "bash"})
            yield _sse("capability", {"run_id": "r", "type": "tool_result",
                "tool": "bash", "capability_id": tid, "status": "ok"})
            yield round_complete("r", [{"id": tid}])
            yield _sse("delta", {"run_id": "r", "phase": "commentary", "delta": "Synthesis."})
            yield _sse("delta", {"run_id": "r", "phase": "final_answer", "delta": f"Partial {number}."})
        yield _sse("delta", {"run_id": "r", "delivery": "terminal", "delta": "Final "})
        await release.wait()
        yield _sse("delta", {"run_id": "r", "delivery": "terminal", "delta": "answer."})
        yield _sse("done", {"run_id": "r", "status": "completed"})

    async def consume():
        async for frame in translate_to_v2(runtime(), run_id="r", session_id="s", ping_interval_s=999):
            received.append(parse(frame))
            if received[-1][0] == "content_block_delta" and received[-1][1].get("delta", {}).get("text") == "Final ":
                release.set()

    await asyncio.wait_for(consume(), timeout=5)
    boundary = [i for i, (kind, data) in enumerate(received)
                if kind == "system_event" and data.get("kind") == "final_answer_start"]
    assert len(boundary) == 1
    rounds = [i for i, (kind, data) in enumerate(received)
              if kind == "system_event" and data.get("kind") == "round_complete"]
    texts = [(i, data["delta"]["text"]) for i, (kind, data) in enumerate(received)
             if kind == "content_block_delta" and data.get("delta", {}).get("type") == "text_delta"]
    assert rounds[0] < texts[0][0] < rounds[1] < boundary[0]
    assert "".join(text for _, text in texts) == "Synthesis.Partial 0.Synthesis.Partial 1.Final answer."
    assert boundary[0] < next(i for i, text in texts if text == "Final ")
    assert not any(kind == "system_event" and data.get("kind") == "provisional_text_delta"
                   for kind, data in received)


@pytest.mark.asyncio
async def test_untagged_compatibility_text_is_live_and_done_never_invents_delivery():
    release = asyncio.Event()
    seen = []
    async def source():
        yield _sse('run', {'run_id': 'r'})
        yield _sse('working_step', {'run_id': 'r', 'tool_id': 'a', 'tool': 'bash',
                                  'er_vaerktoej': True, 'status': 'running'})
        yield _sse('delta', {'run_id': 'r', 'delta': 'Unclassified live text.'})
        await release.wait()
        yield _sse('done', {'run_id': 'r', 'status': 'completed'})
    async def consume():
        async for frame in translate_to_v2(source(), run_id='r', session_id='s', ping_interval_s=999):
            kind, data = parse(frame)
            seen.append((kind, data))
            if kind == 'content_block_delta' and data.get('delta', {}).get('text') == 'Unclassified live text.':
                release.set()
    await asyncio.wait_for(consume(), timeout=1)
    assert not any(k == 'system_event' and d['kind'] in ('final_answer_start', 'provisional_text_delta')
                   for k, d in seen)


@pytest.mark.asyncio
async def test_runtime_commit_is_required_and_terminal_whitespace_keeps_its_role():
    from core.services.visible_lifecycle_stream import work_content_stream
    @work_content_stream
    async def invalid():
        yield _sse('delta', {'run_id': 'r', 'delta': 'Answer', 'delivery': 'terminal'})
    with pytest.raises(RuntimeError, match='without runtime delivery commitment'):
        _ = [frame async for frame in invalid()]
    @work_content_stream
    async def valid():
        yield _sse('delivery_committed', {'run_id': 'r'})
        yield _sse('delta', {'run_id': 'r', 'delta': 'Answer ', 'delivery': 'terminal'})
        yield _sse('done', {'run_id': 'r'})
    frames = [parse(frame) async for frame in valid()]
    text = [data for kind, data in frames if kind == 'delta']
    assert text == [{'run_id': 'r', 'delta': 'Answer ', 'delivery': 'terminal', 'phase': 'final_answer'}]

@pytest.mark.asyncio
async def test_declared_partial_answer_reaches_relay_before_later_work():
    from core.services.visible_lifecycle_stream import work_content_stream

    @work_content_stream
    async def source():
        yield _sse('run', {'run_id': 'r'})
        yield _sse('delta', {'run_id': 'r', 'delta': 'Syntese.\n[[jarvis:ans'})
        yield _sse('delta', {'run_id': 'r', 'delta': 'wer]]Resultatet er 42.'})
        yield _sse('working_step', {'run_id': 'r', 'tool_id': 'late', 'er_vaerktoej': True,
                                    'action': 'bash', 'status': 'running'})
        yield _sse('delta', {'run_id': 'r', 'delta': 'Senere arbejde.'})
        yield _sse('done', {'run_id': 'r', 'status': 'completed'})

    frames = [parse(frame) async for frame in translate_to_v2(source(), run_id='r', session_id='s', ping_interval_s=999)]
    starts = [(i, data) for i, (kind, data) in enumerate(frames)
              if kind == 'content_block_start' and data['content_block'].get('code_answer_start')]
    assert len(starts) == 1
    start, data = starts[0]
    answer = ''.join(d['delta'].get('text', '') for kind, d in frames
                     if kind == 'content_block_delta' and d['index'] == data['index'])
    assert answer == 'Resultatet er 42.'
    late = next(i for i, (kind, data) in enumerate(frames)
                if kind == 'content_block_start' and data['content_block'].get('type') == 'tool_use')
    assert start < late
    assert not any(kind == 'system_event' and data.get('kind') == 'final_answer_start' for kind, data in frames)
